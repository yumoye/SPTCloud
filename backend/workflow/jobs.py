"""Long-running SPTnet programs on the compute instance: start, stop and status.

Each program runs detached from SSM in its own process group. A PID file, an exit file and a log
file on the instance describe it, so the web server itself keeps no state.
"""

import base64
import gzip
import io
import json
import shlex
import tarfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from .errors import Conflict, RemoteError
from .remote import run_script

PROGRAMS = Path(__file__).parent / "programs"


@dataclass(frozen=True)
class Job:
    name: str
    command: str
    params: dict

    @property
    def params_file(self) -> str:
        return params_file(self.name)


def params_file(name: str) -> str:
    return f"{settings.SPTNET['PARAMS_DIR']}/{name}.json"


@lru_cache
def _programs() -> str:
    """The folder "programs" as a compressed archive in Base64."""

    def only_root_may_write(entry: tarfile.TarInfo) -> tarfile.TarInfo:
        entry.mode = 0o644  # root runs these files, whatever their mode is on the web instance
        return entry

    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
        for path in sorted(PROGRAMS.iterdir()):
            if path.is_file():
                archive.add(path, path.name, filter=only_root_may_write)
    return base64.b64encode(buffer.getvalue()).decode()


def _matlab(program: str, name: str, folder: str) -> str:
    sptnet = settings.SPTNET

    def text(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    code = (
        f"addpath(genpath({text(sptnet['CODE'] + '/PSF-toolbox')})); "
        f"addpath({text(sptnet['PROGRAMS_DIR'])}); "
        f"{program}({text(params_file(name))}, {text(folder)}); exit;"
    )
    return (
        f"export LD_LIBRARY_PATH={shlex.quote(sptnet['MATLAB_LIBRARY_PATH'])}\n"
        f"export MLM_LICENSE_FILE={shlex.quote(sptnet['MATLAB_LICENSE'])}\n"
        # Without the catch, a MATLAB error would leave the process waiting at its prompt.
        f"{shlex.quote(sptnet['MATLAB'])} -nodisplay -nosplash -r "
        + shlex.quote(f"try, {code} catch e, disp(getReport(e)); exit(1); end")
    )


def _python(step: str) -> str:
    sptnet = settings.SPTNET
    program = f"{sptnet['PROGRAMS_DIR']}/run_sptnet.py"
    parts = [sptnet["PYTHON"], "-u", program, step, params_file(step), sptnet["CODE"]]
    return shlex.join(parts)


def simulation(params: dict) -> Job:
    folder = settings.SPTNET["TRAINING_DATA_DIR"]
    return Job("simulation", _matlab("sptcloud_simulate", "simulation", folder), params)


PREVIEW_FILES = {
    "psf_clean": "psf_clean.png",
    "psf_noise": "psf_noise.png",
    "pupil_mag": "pupil_mag.png",
    "pupil_phase": "pupil_phase.png",
    "video": "preview_video.mp4",
}


def preview(params: dict, upload_urls: dict[str, str]) -> Job:
    """Render the PSF, pupil and example video, then upload them to S3 with presigned URLs."""
    path = settings.SPTNET["PREVIEW_DIR"]
    folder = shlex.quote(path)
    uploads = "\n".join(
        f"curl -fsS -T {shlex.quote(PREVIEW_FILES[key])} {shlex.quote(url)} || FAILED=1"
        for key, url in upload_urls.items()
    )
    # Old files go first, so that a failed run can never show the previous result.
    command = (
        f"mkdir -p {folder}\n"
        f"rm -f {folder}/psf_*.png {folder}/pupil_*.png {folder}/preview_video.*\n"
        f"({_matlab('sptcloud_preview', 'preview', path)}) || exit $?\n"
        f"cd {folder}\n"
        "ffmpeg -nostdin -loglevel error -y -i preview_video.avi"
        " -vf 'pad=ceil(iw/2)*2:ceil(ih/2)*2' -c:v libx264 -pix_fmt yuv420p preview_video.mp4\n"
        f"FAILED=0\n{uploads}\n"
        "exit $FAILED"
    )
    return Job("preview", command, params)


def training(params: dict) -> Job:
    return Job("training", _python("training"), params)


def inference(params: dict) -> Job:
    return Job("inference", _python("inference"), params)


def visualization(params: dict) -> Job:
    folder = settings.SPTNET["RESULT_VIDEO_DIR"]
    return Job("visualization", _matlab("sptcloud_visualize", "visualization", folder), params)


def _prelude(name: str) -> str:
    """Shell variables, and a function that prints the PID of the running program, if any."""
    sptnet = settings.SPTNET
    return f"""
JOB={shlex.quote(name)}
MARK="sptcloud-job-$JOB"
LOG_DIR={shlex.quote(sptnet["LOG_DIR"])}
STATE_DIR={shlex.quote(sptnet["STATE_DIR"])}
PID_FILE="$STATE_DIR/$JOB.pid"
EXIT_FILE="$STATE_DIR/$JOB.exit"
LATEST="$LOG_DIR/$JOB-latest.log"
mkdir -p "$LOG_DIR" "$STATE_DIR"
command_line() {{ tr '\\0' ' ' < "/proc/$1/cmdline" 2>/dev/null || true; }}
is_job() {{ [ -n "$1" ] && [[ "$(command_line "$1")" == *"$MARK "* ]]; }}
running_pid() {{
  local pid; pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if is_job "$pid"; then echo "$pid"; fi
}}
"""


def _values(output: str) -> dict[str, str]:
    return dict(line.split("=", 1) for line in output.splitlines() if "=" in line)


def start(job: Job) -> dict:
    """Write the parameter files and start the program. Only one of each kind runs at a time."""
    sptnet = settings.SPTNET
    output = run_script(
        _prelude(job.name)
        + f"""
exec 9> "$STATE_DIR/$JOB.lock"
flock -w 10 9
PID="$(running_pid)"
if [ -n "$PID" ]; then echo "STATE=busy"; echo "PID=$PID"; exit 0; fi
WORKDIR={shlex.quote(sptnet["ROOT"])}
if [ ! -d "$WORKDIR" ]; then echo "STATE=no_folder"; exit 0; fi
PROGRAMS={shlex.quote(sptnet["PROGRAMS_DIR"])}
mkdir -p "$PROGRAMS"
echo {_programs()} | base64 -d | tar -xz --no-same-owner -C "$PROGRAMS"
{_write(job.params_file, job.params)}
RUN_ID="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
LOG="$LOG_DIR/$JOB-$RUN_ID.log"
: > "$LOG"
ln -sfn "$LOG" "$LATEST"
rm -f "$EXIT_FILE"
cd "$WORKDIR"
setsid nohup bash -c 'bash -c "$1"; echo $? > "$2"' "$MARK" {shlex.quote(job.command)} \
  "$EXIT_FILE" >> "$LOG" 2>&1 < /dev/null 9>&- &
PID=$!
echo "$PID" > "$PID_FILE"
sleep 1
if [ "$(cat "$EXIT_FILE" 2>/dev/null || echo 0)" != "0" ]; then
  echo "STATE=failed"
  echo "REASON=$(tail -n 1 "$LOG" | cut -c1-300)"
  exit 0
fi
echo "STATE=running"
echo "PID=$PID"
echo "RUN_ID=$RUN_ID"
""",
        comment=f"SPTCloud start {job.name}",
    )
    values = _values(output)
    state = values.get("STATE")
    if state == "busy":
        raise Conflict(f"A {job.name} task is already running (PID {values.get('PID')}).")
    if state == "no_folder":
        raise RemoteError(f"The folder {sptnet['ROOT']} does not exist on the compute instance.")
    if state != "running":
        raise RemoteError(f"The {job.name} task stopped at once: {values.get('REASON', '')}")
    return {"state": "running", "pid": int(values["PID"]), "run_id": values["RUN_ID"]}


def status(name: str) -> dict:
    """The state is idle, running, finished, failed or stopped."""
    values = _values(
        run_script(
            _prelude(name)
            + """
PID="$(running_pid)"
if [ -n "$PID" ]; then echo "STATE=running"; echo "PID=$PID"
elif [ -f "$EXIT_FILE" ]; then echo "EXIT=$(cat "$EXIT_FILE")"
elif [ -f "$PID_FILE" ]; then echo "EXIT=lost"
fi
if [ -L "$LATEST" ]; then echo "LOG=$(basename "$(readlink -f "$LATEST")")"; fi
""",
            comment=f"SPTCloud status {name}",
        )
    )
    if "STATE" in values:
        state = "running"
    elif "EXIT" in values:
        state = {"0": "finished", "stopped": "stopped"}.get(values["EXIT"], "failed")
    else:
        state = "idle"
    return {
        "state": state,
        "pid": int(values["PID"]) if "PID" in values else None,
        "log": values.get("LOG"),
    }


def stop(name: str) -> dict:
    """Ask the program to end, and force it after 15 seconds."""
    values = _values(
        run_script(
            _prelude(name)
            + """
PID="$(running_pid)"
if [ -z "$PID" ]; then echo "STATE=idle"; exit 0; fi
# A program that SPTCloud started leads its own process group. Signal the whole group then.
TARGET="$PID"
if [ "$(ps -o pgid= -p "$PID" | tr -d ' ')" = "$PID" ]; then TARGET="-$PID"; fi
echo stopped > "$EXIT_FILE"
kill -TERM -- "$TARGET" 2>/dev/null || true
for _ in $(seq 30); do kill -0 -- "$TARGET" 2>/dev/null || break; sleep 0.5; done
if kill -0 -- "$TARGET" 2>/dev/null; then kill -KILL -- "$TARGET" 2>/dev/null || true; sleep 0.5; fi
echo stopped > "$EXIT_FILE"
if is_job "$PID"; then echo "STATE=running"; else echo "STATE=stopped"; fi
echo "PID=$PID"
""",
            comment=f"SPTCloud stop {name}",
            timeout=40,
        )
    )
    if values.get("STATE") == "running":
        raise RemoteError(f"The {name} task (PID {values['PID']}) could not be stopped.")
    return {
        "state": values.get("STATE", "idle"),
        "pid": int(values["PID"]) if "PID" in values else None,
    }


def read_log(name: str, lines: int) -> dict:
    """The end of the newest log. Progress bars rewrite a line with \\r, so keep its last part."""
    encoded = run_script(
        _prelude(name)
        + f"""
if [ -f "$LATEST" ]; then
  tail -n {int(lines)} "$LATEST" | tail -c 200000 | sed 's/\\r$//; s/.*\\r//' | tail -c 60000 \
    | gzip -c | base64 -w0
fi
""",
        comment=f"SPTCloud log {name}",
    )
    if not encoded.strip():
        return {"text": ""}
    try:
        raw = gzip.decompress(base64.b64decode(encoded.strip()))
    except (ValueError, OSError, EOFError) as error:
        raise RemoteError("The log is too large to show. Request fewer lines.") from error
    return {"text": raw.decode("utf-8", errors="replace")}


def _write(path: str, content: dict) -> str:
    data = base64.b64encode(json.dumps(content, indent=2).encode()).decode()
    folder = shlex.quote(path.rpartition("/")[0])
    return f"mkdir -p {folder}\necho {data} | base64 -d > {shlex.quote(path)}\n"


def save_parameters(name: str, params: dict) -> None:
    run_script(_write(params_file(name), params), comment="SPTCloud save parameters")


def upload_video(path: str, url: str) -> None:
    """Upload a result video to S3. Browsers cannot play AVI, so convert it on the way."""
    run_script(
        f"SOURCE={shlex.quote(path)}\n"
        'if [ ! -f "$SOURCE" ]; then echo "The video no longer exists" >&2; exit 1; fi\n'
        'TARGET="$SOURCE"\n'
        'case "$SOURCE" in *.avi|*.AVI)\n'
        '  TARGET="$(mktemp --suffix=.mp4)"; trap \'rm -f "$TARGET"\' EXIT\n'
        '  ffmpeg -nostdin -loglevel error -y -i "$SOURCE"'
        " -vf 'pad=ceil(iw/2)*2:ceil(ih/2)*2' -c:v libx264 -pix_fmt yuv420p"
        ' -movflags +faststart "$TARGET";;\n'
        "esac\n"
        f'curl -fsS -T "$TARGET" {shlex.quote(url)}\n',
        comment="SPTCloud result video",
        timeout=60,
    )
