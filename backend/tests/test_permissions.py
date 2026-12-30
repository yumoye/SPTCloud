import pytest
from botocore.exceptions import ClientError
from django.urls import get_resolver
from rest_framework.test import APIClient

from workflow.parameters import simulation_defaults


@pytest.fixture
def signed_in(user):
    """A client whose ID token has the given claims."""

    def client(**claims):
        result = APIClient()
        result.force_authenticate(user, token=claims)
        return result

    return client


@pytest.mark.parametrize(
    ("claims", "allowed"),
    [
        ({"email": "ada@test.org", "email_verified": True}, True),
        ({"email": "ADA@test.org", "email_verified": "true"}, True),
        ({"email": "ada@test.org", "email_verified": False}, False),
        ({"email": "ada@test.org"}, False),
        ({"email": "eve@test.org", "email_verified": True}, False),
        ({"email": "", "email_verified": True}, False),
    ],
)
def test_only_listed_and_verified_addresses_run_tasks(signed_in, cloud, claims, allowed):
    client = signed_in(**claims)
    assert client.get("/api/me/").data["can_run"] is allowed
    cloud["ec2"].state = "stopped"
    answer = client.post("/api/instance/start/")
    assert answer.status_code == (202 if allowed else 403)
    assert cloud["ec2"].state == ("pending" if allowed else "stopped")


def test_nobody_runs_tasks_without_a_list(signed_in, settings):
    settings.TASK_RUNNER_EMAILS = set()
    client = signed_in(email="ada@test.org", email_verified=True)
    assert client.post("/api/instance/start/").status_code == 403


def test_a_visitor_can_read_but_change_nothing(signed_in, cloud):
    client = signed_in(email="eve@test.org", email_verified=True)
    assert client.get("/api/parameters/").status_code == 200
    assert client.get("/api/instance/").data == {"state": "running"}
    checked = 0
    for pattern in get_resolver("workflow.urls").url_patterns:
        path = str(pattern.pattern)
        path = path.replace("<step:step>", "training").replace("<job:name>", "training")
        if "<" in path or path == "health/":
            continue
        for method in ("post", "put"):
            answer = getattr(client, method)(f"/api/{path}", simulation_defaults(), format="json")
            assert answer.status_code == 403, path
            assert "may not run tasks" in answer.data["message"]
        checked += 1
    assert checked > 15
    assert not cloud["ssm"].scripts


def test_start_follows_the_state_of_the_instance(api, cloud):
    assert api.post("/api/instance/start/").data == {"state": "running"}
    cloud["ec2"].state = "stopping"
    answer = api.post("/api/instance/start/")
    assert answer.status_code == 409
    assert "shutting down" in answer.data["message"]


def test_an_instance_that_is_off_has_its_own_error(api, cloud, monkeypatch):
    def refuse(**_):
        raise ClientError({"Error": {"Code": "InvalidInstanceId"}}, "SendCommand")

    monkeypatch.setattr(cloud["ssm"], "send_command", refuse)
    answer = api.get("/api/monitoring/gpu/")
    assert answer.status_code == 503
    assert answer.data["code"] == "instance_off"
