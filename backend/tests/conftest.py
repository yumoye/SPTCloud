import subprocess
import sys

import h5py
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from workflow import aws, remote

from .fakes import FakeCloudWatch, FakeDynamoDb, FakeEc2, FakeS3, FakeSqs, FakeSsm

# Imitates MATLAB: checks the parameter file, and writes what the real programs write.
FAKE_MATLAB = """#!/bin/bash
CODE="${@: -1}"
echo "matlab: $CODE"
FILE="$(sed -E "s/.*sptcloud_[a-z]+\\('([^']+)'.*/\\1/" <<< "$CODE")"
[ -s "$FILE" ] || exit 9
case "$CODE" in
  *sptcloud_simulate*) sleep 60;;
  *sptcloud_preview*)
    cd preview
    for f in psf_clean psf_noise pupil_mag pupil_phase; do echo png > $f.png; done
    ffmpeg -nostdin -loglevel error -y -f lavfi -i testsrc=size=64x64:rate=10:duration=1 \\
      -c:v mpeg4 preview_video.avi;;
  *sptcloud_visualize*) echo "Undefined function"; exit 1;;
esac
"""

# Imitates SPTnet: asks in dialogs, like the original scripts.
FAKE_TOOLBOX = """
class SPTnet_toolbox:
    def __init__(self, **settings):
        self.__dict__.update(settings)
"""
FAKE_TRAINING = """
import argparse, time
from tkinter import Tk
from tkinter.filedialog import askdirectory, askopenfilename
import torch
from SPTnet_toolbox import *
Tk().withdraw()
folder = askdirectory(initialdir=".", title="folder")
p = argparse.ArgumentParser()
p.add_argument("-b", "--batch-size", type=int)
p.add_argument("-lr", "--learning-rate", type=float)
args = p.parse_args()
Tk().withdraw()
files = askopenfilename(multiple=True, initialdir=".", title="data")
spt = SPTnet_toolbox(path_saved_model=folder + "/trained_model", momentum=0.9, num_queries="20")
optimizer = torch.optim.AdamW(["weights"], lr=args.learning_rate, weight_decay=0.01)
print("settings", args.batch_size, spt.path_saved_model, spt.momentum, spt.num_queries, optimizer)
open(spt.path_saved_model, "w").close()
record = open(spt.path_saved_model + "training_log.txt", "a")
for epoch in range(1, 4):
    record.write("\\nepoch %d, t_loss: %s, v_loss: %s" % (epoch, 1 / epoch, 2 / epoch))
    record.write(", t_cls_loss: 1e-3")
    record.write(", v_bg_loss: 0.5")
    print("( epoch", epoch, ")")
time.sleep(60)
"""
FAKE_INFERENCE = """
import torch
from tkinter.filedialog import askopenfilename
print("device", torch.device('cuda:0'))
print("model", askopenfilename(title="model"))
print("data", askopenfilename(multiple=True, title="data"))
"""
FAKE_TORCH = """
from types import SimpleNamespace
manual_seed = print
def make(name):
    return lambda weights, **settings: f"{name} {settings}"
device = str
cuda = SimpleNamespace(is_available=lambda: True)
optim = SimpleNamespace(AdamW=make("AdamW"), Adam=make("Adam"), SGD=make("SGD"))
"""


@pytest.fixture
def sptnet(settings, tmp_path):
    """An SPTnet folder with small programs in place of the real algorithms."""
    root = tmp_path / "SPTnet folder"  # the space checks the quoting
    code = tmp_path / "SPTnet code"
    root.mkdir()
    code.mkdir()
    (code / "SPTnet_toolbox.py").write_text(FAKE_TOOLBOX)
    (code / "SPTnet_training.py").write_text(FAKE_TRAINING)
    (code / "SPTnet_inference.py").write_text(FAKE_INFERENCE)
    (code / "torch.py").write_text(FAKE_TORCH)
    matlab = tmp_path / "matlab"
    matlab.write_text(FAKE_MATLAB)
    matlab.chmod(0o755)
    settings.SPTNET = {
        **{
            key: value.replace(settings.SPTNET["ROOT"], str(root))
            for key, value in settings.SPTNET.items()
        },
        "CODE": str(code),
        "LOG_DIR": str(tmp_path / "logs"),
        "STATE_DIR": str(tmp_path / "state"),
        "PYTHON": sys.executable,
        "MATLAB": str(matlab),
    }
    return root


@pytest.fixture
def dataset(sptnet):
    """Writes a file like those of MATLAB: videos x frames x width x height."""

    def write(folder="trainingdata", name="a.mat", videos=125, frames=30, size=64):
        path = sptnet / folder / name
        path.parent.mkdir(exist_ok=True)
        with h5py.File(path, "w") as file:
            file.create_dataset("timelapsedata", (videos, frames, size, size), "f4")
            file.create_dataset("Hlabel", (10, videos), "f4")
        return str(path)

    return write


@pytest.fixture(autouse=True)
def cloud(monkeypatch, tmp_path):
    services = {
        "ssm": FakeSsm(),
        "s3": FakeS3(tmp_path / "bucket"),
        "sqs": FakeSqs(),
        "dynamodb": FakeDynamoDb(),
        "cloudwatch": FakeCloudWatch(),
        "ec2": FakeEc2(),
    }
    monkeypatch.setattr(aws, "client", services.__getitem__)
    monkeypatch.setattr(remote.time, "sleep", lambda _: None)
    return services


@pytest.fixture
def user(db):
    return get_user_model().objects.create(username="ada", full_name="Ada", email="ada@test.org")


@pytest.fixture
def api(user):
    client = APIClient()
    client.force_authenticate(user, token={"email": user.email, "email_verified": True})
    return client


@pytest.fixture
def running(api, sptnet):
    """Stops whatever the test started, even when the test fails."""
    yield api
    for name in ("simulation", "preview", "training", "inference", "visualization"):
        api.post(f"/api/{name}/stop/")


@pytest.fixture
def wait_for():
    def wait(check, seconds=15):
        for _ in range(seconds * 5):
            value = check()
            if value:
                return value
            subprocess.run(["sleep", "0.2"], check=True)  # time.sleep is patched
        raise AssertionError("Timed out")

    return wait
