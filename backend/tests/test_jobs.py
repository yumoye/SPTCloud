import base64
import io
import json
import os
import subprocess
import tarfile

import pytest

from workflow import jobs
from workflow.parameters import simulation_defaults, training_defaults


@pytest.fixture
def simulation_params():
    return simulation_defaults()


@pytest.fixture
def training_params(sptnet):
    return training_defaults()


def test_simulation_writes_parameters_runs_and_stops(running, sptnet, simulation_params):
    answer = running.post("/api/simulation/start/", simulation_params, format="json")
    assert answer.status_code == 202, answer.data
    pid = answer.data["pid"]
    assert running.get("/api/simulation/status/").data["state"] == "running"

    written = json.loads((sptnet / "parameters/simulation.json").read_text())
    assert written == simulation_params
    assert (sptnet / "programs/sptcloud_simulate.m").exists()
    assert (sptnet / "programs/NOTICE").exists()  # the license of SPTnet

    again = running.post("/api/simulation/start/", simulation_params, format="json")
    assert again.status_code == 409
    assert "already running" in again.data["message"]

    assert running.post("/api/simulation/stop/").data == {"state": "stopped", "pid": pid}
    assert running.get("/api/simulation/status/").data["state"] == "stopped"
    # The child processes must be gone as well.
    groups = subprocess.run(["ps", "-eo", "pgid="], capture_output=True, text=True).stdout.split()
    assert str(pid) not in groups


def test_stop_without_a_running_task(running):
    assert running.post("/api/training/stop/").data == {"state": "idle", "pid": None}


def test_training_log_and_losses(running, sptnet, training_params, dataset, wait_for):
    dataset()
    training_params |= {"momentum": 0.8, "optimizer": "Adam", "learning_rate": 0.002}
    answer = running.post("/api/training/start/", training_params, format="json")
    assert answer.status_code == 202, answer.data
    # The record of SPTnet must arrive while the training still runs.
    rows = wait_for(lambda: running.get("/api/training/losses/").data)
    assert rows[1] == {"epoch": 2, "train_loss": 0.5, "val_loss": 1.0, "train_cls_loss": 0.001}
    log = running.get("/api/training/log/").data["text"]
    model = sptnet / "train/trainedmodel/SPTnet_v1"
    assert f"settings 24 {model} 0.8 30 Adam {{'lr': 0.002, 'weight_decay': 1e-05}}" in log
    assert "\n42\n" in log  # the seed
    assert [f["name"] for f in running.get("/api/files/models/").data] == ["SPTnet_v1"]

    # A second run must not overwrite the model.
    running.post("/api/training/stop/")
    again = running.post("/api/training/start/", training_params, format="json")
    assert again.status_code == 502
    assert "already exists" in again.data["message"]


@pytest.mark.parametrize(
    ("data", "change", "message"),
    [
        (None, {}, "Run a simulation first"),
        ({"size": 32}, {}, "32 x 32 pixels"),
        ({"videos": 126}, {}, "multiple of 5"),
        ({"videos": 100}, {}, "fewer than one batch"),
        ({}, {"num_queries": 10}, "must be larger than 10"),
    ],
)
def test_training_explains_unsuitable_data(
    running, training_params, dataset, wait_for, data, change, message
):
    if data is not None:
        dataset(**data)
    running.post("/api/training/start/", training_params | change, format="json")
    wait_for(lambda: running.get("/api/training/status/").data["state"] == "failed")
    assert message in running.get("/api/training/log/").data["text"]


def test_training_needs_a_gpu(api, training_params):
    answer = api.post("/api/training/start/", training_params | {"use_gpu": False}, format="json")
    assert answer.status_code == 400
    assert "GPU" in answer.data["fields"]["use_gpu"]


@pytest.mark.parametrize("use_gpu, device", [(True, "cuda:0"), (False, "cpu")])
def test_inference_finishes(use_gpu, device, running, training_params, sptnet, dataset, wait_for):
    missing = running.post("/api/inference/start/", training_params, format="json")
    assert missing.status_code == 400
    assert set(missing.data["fields"]) == {"trained_model_path", "test_data_path"}

    model = sptnet / "model"
    model.touch()
    data = dataset("testingdata", videos=2)
    training_params |= {"trained_model_path": str(model), "test_data_path": data}
    training_params["use_gpu"] = use_gpu
    answer = running.post("/api/inference/start/", training_params, format="json")
    assert answer.status_code == 202, answer.data
    wait_for(lambda: running.get("/api/inference/status/").data["state"] == "finished")
    log = running.get("/api/inference/log/").data["text"]
    assert f"device {device}\nmodel {model}\ndata ('{data}',)" in log


def test_a_program_that_fails_is_reported(running, training_params, sptnet):
    for name in ("test_data_file", "inference_output_file"):
        training_params[name] = f"{sptnet}/train/{name}"
    answer = running.post("/api/visualization/start/", training_params, format="json")
    assert answer.status_code == 502
    assert "Undefined function" in answer.data["message"]
    assert running.get("/api/visualization/status/").data["state"] == "failed"


def test_preview_uploads_files(running, simulation_params, wait_for, cloud, monkeypatch):
    answer = running.post("/api/preview/start/", simulation_params, format="json")
    assert answer.status_code == 202, answer.data
    url = f"/api/preview/{answer.data['id']}/"
    wait_for(lambda: running.get(url).data["state"] != "running")
    detail = running.get(url).data
    assert detail["state"] == "finished", running.get("/api/preview/log/").data["text"]
    assert set(detail["files"]) == {"psf_clean", "psf_noise", "pupil_mag", "pupil_phase", "video"}

    # The finished preview stays available while the instance is off.
    with monkeypatch.context() as patch:
        patch.setattr(cloud["ssm"], "send_command", None)
        assert running.get(url).data["state"] == "finished"

    archive = running.get(f"{url}archive/")
    assert archive["Content-Type"] == "application/zip"
    assert archive.content.startswith(b"PK")


def test_carriage_returns_in_the_log(api, sptnet, settings):
    os.makedirs(settings.SPTNET["LOG_DIR"])
    log = f"{settings.SPTNET['LOG_DIR']}/training-latest.log"
    with open(log, "w", newline="") as file:
        file.write("start\r\n10%\r50%\r100%\ndone\n")
    assert api.get("/api/training/log/").data["text"] == "start\n100%\ndone\n"


def test_only_root_may_change_the_programs():
    archive = tarfile.open(fileobj=io.BytesIO(base64.b64decode(jobs._programs())))
    assert {entry.mode for entry in archive} == {0o644}
