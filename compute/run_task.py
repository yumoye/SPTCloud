"""Runs one SPTnet task in a container of AWS Batch.

AWS Lambda passes the task in environment variables. This program gets the parameters and the input
files from S3, runs the same program as the compute instance does, and stores the results in S3.
"""

import hashlib
import json
import os
import re
import resource
import signal
import subprocess
import sys
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

from workspace import Workspace

PROGRAMS = "/opt/sptcloud/programs"
COMPILED = "/opt/sptcloud/compiled"  # only in the image with the MATLAB Runtime
UPLOAD_INTERVAL = 300  # seconds, so that a long training loses little if it fails


def inputs(step, params):
    """The absolute paths, files or folders, that a step reads."""
    if step == "simulation":
        return []
    if step == "training":
        # The model as well: the program refuses to overwrite one that already exists.
        model = os.path.join(params["path_saved_model"], params["save_model_name"])
        return [params["training_data_path"], model]
    if step == "inference":
        return [params["trained_model_path"], params["test_data_path"]]
    return [params["test_data_file"], params["inference_output_file"]]


def command(step, params_file, root, sptnet):
    if step in {"training", "inference"}:
        return ["python", "-u", f"{PROGRAMS}/run_sptnet.py", step, params_file, sptnet]
    program, folder = {
        "simulation": ("sptcloud_simulate", f"{root}/trainingdata"),
        "visualization": ("sptcloud_visualize", f"{root}/train/videos"),
    }[step]
    compiled = Path(COMPILED, f"run_{program}.sh")
    if compiled.is_file():
        if os.environ.get("AGREE_TO_MATLAB_RUNTIME_LICENSE") != "yes":
            sys.exit("Accept the MATLAB Runtime license: AGREE_TO_MATLAB_RUNTIME_LICENSE=yes")
        return [str(compiled), os.environ["MATLAB_RUNTIME_ROOT"], params_file, folder]

    def text(value):
        return "'" + value.replace("'", "''") + "'"

    code = (
        f"addpath(genpath({text(sptnet + '/PSF-toolbox')})); addpath({text(PROGRAMS)}); "
        f"{program}({text(params_file)}, {text(folder)});"
    )
    return ["matlab", "-batch", code]


def relative(path, root):
    name = os.path.relpath(path, root)
    if name == ".." or name.startswith("../"):
        sys.exit(f"{path} is outside of {root}.")
    return "" if name == "." else name + ("/" if path.endswith("/") else "")


def seed(task):
    """The random seed of a simulation, from the ID of its task. It differs between tasks, also when
    they start at the same moment, and stays the same when AWS Batch repeats a task."""
    return int.from_bytes(hashlib.sha256(task.encode()).digest()[:4], "big")


def problem(code, lines):
    """One line that says why a program failed. The website shows it, without paths and accounts."""
    if code == 0:
        return None
    if code in (-signal.SIGKILL, 128 + signal.SIGKILL):  # the second comes from a shell script
        return "The program was killed. It probably needed more memory than the task has."
    lines = [line.strip() for line in lines if line.strip()]
    # MATLAB says the number of a license error first, and prints advice after it.
    for line in lines:
        if re.search(r"licens\w* (manager )?error", line, re.I):
            return line
    return lines[-1] if lines else None


def measure(step, seconds, before):
    """One line of JSON for the log: the time and the memory of the program, without the transfer
    of files. The peak of the container also has this program and the files that Linux caches."""
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = usage.ru_utime + usage.ru_stime - before.ru_utime - before.ru_stime
    measured = {
        "step": step,
        "program_seconds": round(seconds, 1),
        "cpu_seconds": round(cpu, 1),
        "largest_process_mib": round(usage.ru_maxrss / 1024),
    }
    try:
        peak = int(Path("/sys/fs/cgroup/memory.peak").read_text())
        measured["container_peak_mib"] = round(peak / 1024**2)
    except (OSError, ValueError):
        pass  # an older version of Linux
    return "measured " + json.dumps(measured)


def run(step, config_path, bucket, root, sptnet, s3, interval=UPLOAD_INTERVAL):
    config = urlparse(config_path)
    params_file = Path(root, "parameters", f"{step}.json")
    params_file.parent.mkdir(parents=True, exist_ok=True)
    s3.download_file(config.netloc, config.path.lstrip("/"), str(params_file))
    params = json.loads(params_file.read_text())

    folder = config.path.lstrip("/").rpartition("/")[0]
    task = folder.rpartition("/")[2]
    if step == "simulation" and "seed" not in params:
        params["seed"] = seed(task)
        params_file.write_text(json.dumps(params))
    workspace = Workspace(s3, bucket, root, task=task)
    for path in inputs(step, params):
        for name in workspace.pull(relative(path, root)):
            print("downloaded", name, flush=True)

    results = []
    before, start = resource.getrusage(resource.RUSAGE_CHILDREN), time.monotonic()
    process = subprocess.Popen(
        command(step, str(params_file), root, sptnet),
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    lines = deque(maxlen=50)

    def show():
        for line in process.stdout:
            print(line, end="", flush=True)
            lines.append(line)

    reader = threading.Thread(target=show, daemon=True)
    reader.start()
    # Batch sends SIGTERM when somebody cancels the job. The results so far are still uploaded.
    signal.signal(signal.SIGTERM, lambda *_: process.terminate())
    while True:
        try:
            code = process.wait(interval)
            break
        except subprocess.TimeoutExpired:
            results += workspace.push()
    measured = measure(step, time.monotonic() - start, before)
    reader.join(10)
    print(measured, flush=True)
    results += workspace.push(quiet=0)

    # A repeated visualization, for example, makes the same videos again. They count as results too.
    files = sorted({*results, *workspace.already_there})
    result = {"exit_code": code, "files": files, "problem": problem(code, lines)}
    s3.put_object(
        Bucket=bucket,
        Key=f"{folder}/result.json",
        Body=json.dumps(result, indent=2).encode(),
        ContentType="application/json",
    )
    print(f"The {step} ended with exit code {code}.", flush=True)
    return code


if __name__ == "__main__":
    import boto3

    env = os.environ
    exit_code = run(
        env["TASK_TYPE"],
        env["CONFIG_S3_PATH"],
        env["S3_BUCKET"],
        env["SPTNET_ROOT"],
        env.get("SPTNET_CODE", ""),
        boto3.client("s3"),
    )
    sys.exit(0 if exit_code == 0 else 1)
