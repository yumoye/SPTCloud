import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from django.urls import get_resolver
from rest_framework.test import APIClient

from accounts import authentication
from accounts.models import CustomUser, Task
from workflow.parameters import simulation_defaults, training_defaults


def test_defaults_match_supplementary_table_s1(api):
    """The article fixes these values. Change them only together with the article."""
    answer = api.get("/api/parameters/").data
    simulation = answer["simulation"]
    table_s1 = {
        "NA": 1.49,
        "Lambda": 0.69,
        "RefractiveIndex": 1.518,
        "nMed": 1.33,
        "OTFscale_SigmaX": 0.95,
        "OTFscale_SigmaY": 0.95,
        "Pixelsize": 0.157,
        "PSFsize": 128,
        "Photon_Range": [300, 10000],
        "Bg_Range": [1, 50],
        "Perlin_Bg_Range": [1, 50],
        "Frames": 30,
        "Image_dims": 64,
        "Max_particles": 10,
        "Num_file": 100,
        "Videos_per_file": 1000,
    }
    assert {key: simulation[key] for key in table_s1} == table_s1
    assert simulation["Zernike_Magnitude"] == [1, 0, 0]
    training = answer["training"]
    assert training["batch_size"] == 24
    assert training["learning_rate"] == 0.0001
    assert training["optimizer"] == "AdamW"
    assert training["num_queries"] == training["number_of_frame"] == 30
    assert training["image_size"] == 64


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"NA": 1.6}, "NA"),
        ({"Photon_Range": [10, 5]}, "Photon_Range"),
        ({"Photon_Range": "1,5"}, "Photon_Range"),
        ({"Num_file": 0}, "Num_file"),
        ({"Zernike_Phase": [0, 0]}, "Zernike_Phase"),
        ({"Zernike_Magnitude": [0, 0, 0]}, "Zernike_Magnitude"),
        ({"Image_dims": 256}, "Image_dims"),
        ({"seed": 2**32}, "seed"),
    ],
)
def test_invalid_simulation_parameters(api, cloud, change, field):
    answer = api.put("/api/parameters/simulation/", simulation_defaults() | change, format="json")
    assert answer.status_code == 400
    assert field in answer.data["fields"]
    assert not cloud["ssm"].scripts


@pytest.mark.parametrize(
    "change",
    [
        {"training_data_path": "/etc/"},
        {"training_data_path": "{root}/../../etc"},
        {"save_model_name": "x; rm -rf /"},
    ],
)
def test_invalid_training_parameters(api, sptnet, cloud, change):
    change = {key: value.replace("{root}", str(sptnet)) for key, value in change.items()}
    answer = api.put("/api/parameters/training/", training_defaults() | change, format="json")
    assert answer.status_code == 400
    assert not cloud["ssm"].scripts


def test_saved_parameters_are_kept_in_s3(api, sptnet, tmp_path, user):
    answer = api.put("/api/parameters/training/", training_defaults(), format="json")
    assert answer.status_code == 200, answer.data
    saved = json.loads((sptnet / "parameters/training.json").read_text())
    (copy,) = (tmp_path / f"bucket/configurations/{user.id}/training").iterdir()
    assert json.loads(copy.read_text()) == saved


def test_every_endpoint_needs_a_sign_in(db):
    client = APIClient()
    samples = {
        "<step:step>": "training",
        "<job:name>": "training",
        "<kind:kind>": "models",
        "<uuid:preview_id>": "0" * 8 + "-0000-0000-0000-" + "0" * 12,
        "<str:name>": "a.mat",
        "<int:index>": "0",
    }
    checked = 0
    for pattern in get_resolver("workflow.urls").url_patterns:
        path = str(pattern.pattern)
        if path == "health/":
            continue
        for placeholder, value in samples.items():
            path = path.replace(placeholder, value)
        for method in ("get", "post", "put"):
            assert getattr(client, method)(f"/api/{path}").status_code == 401, path
        checked += 1
    assert checked > 20
    assert client.get("/api/health/").data == {"status": "ok"}


@pytest.fixture
def sign(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    class Keys:
        def get_signing_key_from_jwt(self, token):
            return type("Key", (), {"key": key.public_key()})

    monkeypatch.setattr(authentication, "_jwks_client", lambda url: Keys())

    def make(**changes):
        claims = {
            "sub": "abc",
            "email": "ada@test.org",
            "name": "Ada",
            "aud": "test-client",
            "iss": "https://cognito-idp.us-east-2.amazonaws.com/us-east-2_test",
            "token_use": "id",
            "exp": 4102444800,
        }
        return jwt.encode(claims | changes, key, algorithm="RS256")

    return make


def test_cognito_sign_in_creates_the_account_once(db, sign):
    # An account from before Cognito holds the same username.
    CustomUser.objects.create(username="ada@test.org")
    client = APIClient(headers={"Authorization": f"Bearer {sign()}"})
    for _ in range(2):
        assert client.get("/api/me/").data == {
            "name": "Ada",
            "email": "ada@test.org",
            "can_run": False,
            "batch": True,
        }
    assert CustomUser.objects.filter(cognito_sub="abc").count() == 1


@pytest.mark.parametrize("name", ["SQS_TASK_QUEUE_URL", "DYNAMODB_TASK_TABLE"])
def test_the_website_knows_that_batch_is_missing(api, settings, name):
    setattr(settings, name, "")
    assert api.get("/api/me/").data["batch"] is False


@pytest.mark.parametrize(
    "changes", [{"aud": "other"}, {"exp": 1}, {"iss": "https://evil.test"}, {"token_use": "access"}]
)
def test_wrong_tokens_are_refused(db, sign, changes):
    client = APIClient(headers={"Authorization": f"Bearer {sign(**changes)}"})
    assert client.get("/api/me/").status_code == 401


def test_batch_task_submission(api, cloud, tmp_path, user):
    body = {"task_type": "simulation", "config": simulation_defaults()}
    answer = api.post("/api/tasks/", body, format="json")
    assert answer.status_code == 201, answer.data
    task = Task.objects.get()
    assert task.status == "queued"
    assert (tmp_path / f"bucket/tasks/{user.id}/{task.task_id}/sim_params.json").exists()
    assert json.loads(cloud["sqs"].messages[0]) == {
        "task_id": task.task_id,
        "user_id": user.id,
        "task_type": "simulation",
        "config_s3_path": f"s3://test-bucket/tasks/{user.id}/{task.task_id}/sim_params.json",
    }
    assert [t["task_id"] for t in api.get("/api/tasks/").data] == [task.task_id]


def test_a_simulation_can_have_a_seed(api, cloud, tmp_path, user):
    for config in (simulation_defaults(), simulation_defaults() | {"seed": 7}):
        body = {"task_type": "simulation", "config": config}
        task_id = api.post("/api/tasks/", body, format="json").data["task_id"]
        file = tmp_path / f"bucket/tasks/{user.id}/{task_id}/sim_params.json"
        assert json.loads(file.read_text()) == config


def test_batch_task_status_comes_from_dynamodb(api, cloud, user):
    for name in ("task_1", "task_2"):
        Task.objects.create(task_id=name, user=user, task_type="training", status="queued")
    cloud["dynamodb"].items["task_1"] = {
        "task_id": "task_1",
        "status": "finished",
        "instance_id": "i-1",
        "started_time": "2026-01-01T00:00:00+00:00",
        "finished_time": "2026-01-01T01:00:00+00:00",
        "result_s3_path": "s3://test-bucket/tasks/1/task_1/result.json",
    }
    answer = {task["task_id"]: task for task in api.get("/api/tasks/").data}
    assert answer["task_1"]["status"] == "finished"
    assert answer["task_1"]["instance_id"] == "i-1"
    assert answer["task_2"]["status"] == "queued"  # Lambda has not seen it yet
    # The database keeps the result, so a finished task needs no more requests.
    cloud["dynamodb"].items.clear()
    assert Task.objects.get(task_id="task_1").finished_time.hour == 1


@pytest.mark.parametrize(
    "reason, shown",
    [
        ("MathWorks Licensing Error 15.", "MATLAB got no license (error 15)."),
        ("License Manager Error -15", "MATLAB got no license (error 15)."),
        ("OutOfMemoryError: Container killed due to memory usage", "more memory"),
        ("Host EC2 (instance i-0abc) terminated.", "AWS ended the instance"),
        ("Essential container in task exited", None),
        (
            "There are no .mat files in /opt/sptcloud/workspace/trainingdata/. Run a simulation.",
            "There are no .mat files in trainingdata/. Run a simulation.",
        ),
        ("/opt/sptcloud/workspace/train/a b/m already exists.", "b/m already exists."),
        (
            "No access to arn:aws:s3:::x/y by 123456789012 at 27000@ip-10-0-0-1, 10.0.0.1:80",
            "No access to … by … at … …",
        ),
    ],
)
def test_the_reason_of_a_failed_task_is_safe_to_show(api, cloud, user, reason, shown):
    Task.objects.create(task_id="task_1", user=user, task_type="training", status="queued")
    cloud["dynamodb"].items["task_1"] = {"task_id": "task_1", "status": "failed", "reason": reason}
    for _ in range(2):  # also when the database already says "failed"
        (task,) = api.get("/api/tasks/").data
        assert task["status"] == "failed"
        assert task["reason"] == shown or shown in task["reason"]


def test_failed_submission_is_not_left_queued(api, cloud, monkeypatch):
    def fail(**_):
        raise RuntimeError

    monkeypatch.setattr(cloud["sqs"], "send_message", fail)
    with pytest.raises(RuntimeError):
        api.post(
            "/api/tasks/",
            {"task_type": "simulation", "config": simulation_defaults()},
            format="json",
        )
    assert Task.objects.get().status == "failed"


def test_infrastructure(api):
    answer = api.get("/api/monitoring/infrastructure/").data
    assert answer["instance_state"] == "running"
    assert answer["metrics"]["CPUUtilization"][0]["value"] == 1.5


def test_gpu_readings(api, tmp_path, monkeypatch):
    tool = tmp_path / "bin/nvidia-smi"
    tool.parent.mkdir()
    tool.write_text("#!/bin/sh\necho '0, NVIDIA A10G, 71, 17100, 23028, 65, 110.5, [N/A]'\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", str(tool.parent), prepend=":")
    (gpu,) = api.get("/api/monitoring/gpu/").data["gpus"]
    assert gpu["name"] == "NVIDIA A10G"
    assert gpu["temperature"] == 65
    assert gpu["power_limit"] is None
