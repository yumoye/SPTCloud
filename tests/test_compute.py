"""The programs that exchange data with S3 and run the tasks in the containers of AWS Batch."""

import json
import os
import subprocess
import time
from pathlib import Path

import pytest
import run_task
from workspace import Workspace

ROOT = Path(__file__).parent.parent


def write(path, text, age=60):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    os.utime(path, (time.time() - age,) * 2)


def keys(s3):
    return [item["Key"] for item in s3.list_objects_v2(Bucket="data").get("Contents", [])]


def test_two_machines_share_their_files(s3, tmp_path):
    one, two = (Workspace(s3, "data", tmp_path / name) for name in ("one", "two"))
    write(one.root / "trainingdata/a.mat", "a")
    write(one.root / "train/trainedmodel/new", "still writing", age=0)
    write(one.root / "trainingdata/b.mat.part", "incomplete")
    write(one.root / "train/videos/c.avi.part.avi", "incomplete")
    write(one.root / "parameters/training.json", "{}")
    assert one.push() == ["trainingdata/a.mat"]
    assert one.push() == []
    assert keys(s3) == ["workspace/trainingdata/a.mat"]

    assert two.pull() == ["trainingdata/a.mat"]
    assert (two.root / "trainingdata/a.mat").read_text() == "a"
    assert two.pull() == two.push() == []

    # A new version travels back, also after a restart of the program.
    write(two.root / "trainingdata/a.mat", "a2")
    two = Workspace(s3, "data", two.root)
    assert two.push() == ["trainingdata/a.mat"]
    assert one.pull() == ["trainingdata/a.mat"]
    assert (one.root / "trainingdata/a.mat").read_text() == "a2"


def test_a_download_never_replaces_local_changes(s3, tmp_path):
    workspace = Workspace(s3, "data", tmp_path)
    s3.put_object(Bucket="data", Key="workspace/train/trainedmodel/m", Body=b"old")
    workspace.pull()
    write(tmp_path / "train/trainedmodel/m", "a better epoch", age=0)
    s3.put_object(Bucket="data", Key="workspace/train/trainedmodel/m", Body=b"other")
    assert workspace.pull() == []
    assert (tmp_path / "train/trainedmodel/m").read_text() == "a better epoch"


RESULT = "train/trainedmodel/inference_results/result.mat"


def test_both_versions_stay_when_two_machines_wrote_the_same_file(s3, tmp_path):
    """The compute instance stopped before it uploaded its result, and AWS Batch wrote another."""
    s3.put_bucket_versioning(Bucket="data", VersioningConfiguration={"Status": "Enabled"})
    for known in (False, True):  # whether both sides have had the same file before
        instance = Workspace(s3, "data", tmp_path / f"instance{known}")
        if known:
            write(instance.root / RESULT, "first")
            instance.push()
        write(instance.root / RESULT, "local", age=3600)
        s3.put_object(Bucket="data", Key=f"workspace/{RESULT}", Body=b"batch")  # the same size

        assert instance.pull() == []
        (kept,) = instance.push()
        assert kept.startswith("train/trainedmodel/inference_results/result_20")
        assert kept.endswith(".mat")
        assert instance.pull() == [RESULT]
        assert instance.push() == instance.pull() == []

        assert (instance.root / RESULT).read_text() == "batch"
        assert (instance.root / kept).read_text() == "local"
        for name, text in ((RESULT, b"batch"), (kept, b"local")):
            assert s3.get_object(Bucket="data", Key=f"workspace/{name}")["Body"].read() == text
        s3.delete_object(Bucket="data", Key=f"workspace/{RESULT}")
        s3.delete_object(Bucket="data", Key=f"workspace/{kept}")


def test_a_batch_task_never_replaces_a_file_of_another_machine(s3, tmp_path):
    model, record = "train/trainedmodel/m", "train/trainedmodel/mtraining_log.txt"
    for name in (model, record):
        s3.put_object(Bucket="data", Key=f"workspace/{name}", Body=b"theirs")
    task = Workspace(s3, "data", tmp_path, task="task_1")
    for epoch in ("1", "2"):  # the program goes on with the same files
        write(tmp_path / model, f"epoch {epoch}")
        write(tmp_path / record, f"loss {epoch}")
        assert set(task.push(quiet=0)) == {f"{model}_task_1", record[:-4] + "_task_1.txt"}
    assert task.push(quiet=0) == []
    stored = {
        key: s3.get_object(Bucket="data", Key=key)["Body"].read().decode() for key in keys(s3)
    }
    assert stored == {
        f"workspace/{model}": "theirs",
        f"workspace/{record}": "theirs",
        f"workspace/{model}_task_1": "epoch 2",
        f"workspace/{record[:-4]}_task_1.txt": "loss 2",
    }


LARGE = 9 * 1024 * 1024  # boto3 uploads this in two parts


@pytest.mark.parametrize(
    "size, known",  # known: whether the file was in the bucket before
    [(10, False), (10, True), (LARGE, False)],  # the stand-in for S3 cannot do (LARGE, True)
)
def test_two_tasks_that_finish_together_keep_both_files(s3, tmp_path, size, known):
    """The other task stores its file between the look at the bucket and the upload."""
    name = "trainingdata/trainingvideos_20261226_120000_1.mat"
    task = Workspace(s3, "data", tmp_path, task="task_2")
    if known:
        s3.put_object(Bucket="data", Key=f"workspace/{name}", Body=b"before")
        task.pull()
    write(tmp_path / name, "2" * size)
    look = task._head

    def look_too_early(target):
        found = look(target)
        task._head = look
        s3.put_object(Bucket="data", Key=f"workspace/{name}", Body=b"1" * size)
        return found

    task._head = look_too_early
    other = f"{name[:-4]}_task_2.mat"
    assert task.push(quiet=0) == [other]
    for key, digit in ((name, b"1"), (other, b"2")):
        body = s3.get_object(Bucket="data", Key=f"workspace/{key}")["Body"].read()
        assert body == digit * size
    assert task.push(quiet=0) == []


def test_a_large_new_version_only_replaces_the_known_one(s3, tmp_path):
    etag = s3.put_object(Bucket="data", Key="workspace/train/m", Body=b"before")["ETag"]
    task = Workspace(s3, "data", tmp_path, task="task_1")
    task.pull()
    write(tmp_path / "train/m", "2" * LARGE)
    sent = []
    s3.meta.events.register(
        "before-call.s3.CompleteMultipartUpload",
        lambda params, **_: sent.append(params["headers"].get("If-Match")),
    )
    assert task.push(quiet=0) == ["train/m"]
    assert sent == [etag]


def test_the_same_file_on_both_sides_is_no_conflict(s3, tmp_path):
    big = os.urandom(LARGE)
    (tmp_path / "trainingdata").mkdir()
    for name, content in (("big.mat", big), ("small.mat", b"x")):
        file = tmp_path / "trainingdata" / name
        file.write_bytes(content)
        os.utime(file, (0, 0))
        s3.upload_file(str(file), "data", f"workspace/trainingdata/{name}")
    workspace = Workspace(s3, "data", tmp_path)
    assert workspace.pull() == workspace.push() == []
    # The same without the download, which looks first
    assert Workspace(s3, "data", tmp_path).push() == []
    (tmp_path / ".workspace-state.json").unlink()
    assert Workspace(s3, "data", tmp_path).push() == []
    assert len(keys(s3)) == 2


def test_a_file_that_changes_during_its_upload_is_uploaded_again(s3, tmp_path):
    workspace = Workspace(s3, "data", tmp_path)
    file = tmp_path / "train/m"
    write(file, "epoch 1")
    upload = s3.upload_file

    def slow_upload(*arguments):
        upload(*arguments)
        write(file, "epoch 22")

    s3.upload_file = slow_upload
    assert workspace.push() == []
    s3.upload_file = upload
    assert workspace.push() == ["train/m"]
    assert keys(s3) == ["workspace/train/m"]


def test_names_outside_of_the_workspace_are_ignored(s3, tmp_path):
    for name in ("trainingdata/../../evil", "programs/evil.py", "trainingdata/"):
        s3.put_object(Bucket="data", Key=f"workspace/{name}", Body=b"x")
    assert Workspace(s3, "data", tmp_path).pull() == []


def test_logs(s3, tmp_path):
    logs = tmp_path / "logs"
    write(logs / "training-1Z.log", "epoch 1")
    (logs / "training-latest.log").symlink_to(logs / "training-1Z.log")
    workspace = Workspace(s3, "data", tmp_path / "root")
    assert workspace.push_logs(logs) == ["logs/training-1Z.log"]
    assert workspace.push_logs(logs) == []


@pytest.fixture
def container(s3, tmp_path, monkeypatch):
    """The root folder of a container with small programs in place of Python and MATLAB."""
    root, programs = tmp_path / "workspace", tmp_path / "bin"
    root.mkdir()
    programs.mkdir()
    for name in ("python", "matlab"):
        (programs / name).write_text(
            '#!/bin/bash\nprintf "%s\\n" "$@" > arguments\n'
            "find trainingdata testingdata train -type f 2>/dev/null | sort > inputs\n"
            "mkdir -p train/videos; echo result > train/videos/x.avi\n"
            f"exit $(cat {tmp_path}/code 2>/dev/null || echo 0)\n"
        )
        (programs / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{programs}:{os.environ['PATH']}")

    def run(step, **params):
        s3.put_object(Bucket="data", Key="tasks/7/t1/config.json", Body=json.dumps(params).encode())
        return run_task.run(
            step, "s3://data/tasks/7/t1/config.json", "data", str(root), "/opt/SPTnet", s3
        )

    return root, run


def test_training_gets_its_data_and_stores_its_results(s3, container):
    root, run = container
    for name in ("trainingdata/a.mat", "trainingdata/b.mat", "testingdata/t.mat", "train/other"):
        s3.put_object(Bucket="data", Key=f"workspace/{name}", Body=b"x")
    code = run(
        "training",
        training_data_path=f"{root}/trainingdata/",
        path_saved_model=f"{root}/train/trainedmodel/",
        save_model_name="SPTnet_v1",
    )
    assert code == 0
    assert (root / "inputs").read_text().split() == ["trainingdata/a.mat", "trainingdata/b.mat"]
    assert (root / "arguments").read_text().split("\n")[:-1] == [
        "-u",
        "/opt/sptcloud/programs/run_sptnet.py",
        "training",
        f"{root}/parameters/training.json",
        "/opt/SPTnet",
    ]
    assert "workspace/train/videos/x.avi" in keys(s3)
    result = json.loads(s3.get_object(Bucket="data", Key="tasks/7/t1/result.json")["Body"].read())
    assert result == {"exit_code": 0, "files": ["train/videos/x.avi"], "problem": None}


def test_a_repeated_task_lists_its_results(s3, container):
    root, run = container
    for _ in range(2):  # each task has a new container
        run("simulation")
        body = s3.get_object(Bucket="data", Key="tasks/7/t1/result.json")["Body"].read()
        assert json.loads(body)["files"] == ["train/videos/x.avi"]
        (root / ".workspace-state.json").unlink()
    assert len([key for key in keys(s3) if key.startswith("workspace/")]) == 1


def test_every_simulation_has_its_own_seed(s3, container):
    root, run = container
    file = root / "parameters/simulation.json"
    run("simulation", Frames=30)
    assert json.loads(file.read_text()) == {"Frames": 30, "seed": run_task.seed("t1")}
    run("simulation", seed=7)  # chosen by the user
    assert json.loads(file.read_text()) == {"seed": 7}

    seeds = {run_task.seed(f"task_{number:012x}") for number in range(1000)}
    assert len(seeds) == 1000
    assert all(0 <= value < 2**32 for value in seeds)


def test_visualization_runs_matlab(s3, container):
    root, run = container
    for name in ("testingdata/t.mat", "train/trainedmodel/inference_results/r.mat"):
        s3.put_object(Bucket="data", Key=f"workspace/{name}", Body=b"x")
    run(
        "visualization",
        test_data_file=f"{root}/testingdata/t.mat",
        inference_output_file=f"{root}/train/trainedmodel/inference_results/r.mat",
    )
    assert len((root / "inputs").read_text().split()) == 2
    option, code = (root / "arguments").read_text().strip().split("\n")
    assert option == "-batch"
    assert code.endswith(
        f"sptcloud_visualize('{root}/parameters/visualization.json', '{root}/train/videos');"
    )


def test_compiled_programs_replace_matlab(s3, container, tmp_path, monkeypatch, capfd):
    root, run = container
    program = tmp_path / "compiled/run_sptcloud_simulate.sh"
    write(program, (tmp_path / "bin/matlab").read_text())
    program.chmod(0o755)
    monkeypatch.setattr(run_task, "COMPILED", str(program.parent))
    monkeypatch.setenv("MATLAB_RUNTIME_ROOT", "/opt/matlabruntime/R2023a")
    with pytest.raises(SystemExit, match="Accept the MATLAB Runtime"):
        run("simulation")
    monkeypatch.setenv("AGREE_TO_MATLAB_RUNTIME_LICENSE", "yes")
    assert run("simulation") == 0
    assert (root / "arguments").read_text().split() == [
        "/opt/matlabruntime/R2023a",
        f"{root}/parameters/simulation.json",
        f"{root}/trainingdata",
    ]
    line = next(x for x in capfd.readouterr().out.splitlines() if x.startswith("measured "))
    measured = json.loads(line[len("measured ") :])
    assert measured["step"] == "simulation"
    assert measured["program_seconds"] >= 0 and measured["largest_process_mib"] > 0


def test_a_failed_program_is_reported(s3, container, tmp_path, capfd):
    (tmp_path / "code").write_text("3")
    program = tmp_path / "bin/matlab"
    output = (
        "License checkout failed.",
        "License Manager Error -15",
        "Licensing error: see the manual.",
        "Read the manual.",
    )
    text = "".join(f"echo {line}\n" for line in output)
    program.write_text(program.read_text().replace("exit", text + "exit"))
    assert container[1]("simulation") == 3
    assert "Read the manual." in capfd.readouterr().out
    result = json.loads(s3.get_object(Bucket="data", Key="tasks/7/t1/result.json")["Body"].read())
    assert result["problem"] == "License Manager Error -15"


@pytest.mark.parametrize(
    "code, lines, expected",
    [
        (0, ["done"], None),
        (1, ["Traceback", "ValueError: too small\n", "\n"], "ValueError: too small"),
        (1, [], None),
        (
            -9,
            ["epoch 1"],
            "The program was killed. It probably needed more memory than the task has.",
        ),
        (
            137,
            ["Killed"],
            "The program was killed. It probably needed more memory than the task has.",
        ),
    ],
)
def test_the_problem_is_one_line(code, lines, expected):
    assert run_task.problem(code, lines) == expected


def test_paths_outside_of_the_root_are_refused(container):
    with pytest.raises(SystemExit):
        container[1]("inference", trained_model_path="/etc/passwd", test_data_path="/etc/passwd")


def test_examples_are_copied_once_and_replace_nothing(tmp_path):
    sptnet, root = tmp_path / "SPTnet", tmp_path / "workspace"
    for name in (
        "Example testdata/a b.mat",
        "Example testdata/notes.txt",
        "Example trainingdata/c.mat",
        "Trained models/model",
        "Trained models/README.md",
    ):
        (sptnet / name).parent.mkdir(parents=True, exist_ok=True)
        (sptnet / name).write_text("example")
    (root / "train/trainedmodel").mkdir(parents=True)
    (root / "train/trainedmodel/model").write_text("mine")
    script = ROOT / "compute/instance/copy_examples.sh"

    subprocess.run(["bash", script, sptnet, root], check=True)
    found = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    assert found == {
        ".examples-copied",
        "testingdata/a b.mat",
        "trainingdata/example/c.mat",
        "train/trainedmodel/model",
    }
    assert (root / "train/trainedmodel/model").read_text() == "mine"

    (root / "testingdata/a b.mat").unlink()
    subprocess.run(["bash", script, sptnet, root], check=True)
    assert not (root / "testingdata/a b.mat").exists()
