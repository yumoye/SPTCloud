"""The Lambda functions between the Django backend, AWS Batch and DynamoDB."""

import json

import boto3
import pytest

TASK = {
    "task_id": "task_1",
    "user_id": 7,
    "task_type": "training",
    "config_s3_path": "s3://data/tasks/7/task_1/training_params.json",
}


@pytest.fixture
def table(monkeypatch):
    client = boto3.client("dynamodb")
    client.create_table(
        TableName="tasks",
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": "task_id", "AttributeType": "S"}],
        KeySchema=[{"AttributeName": "task_id", "KeyType": "HASH"}],
    )
    monkeypatch.setenv("TASK_TABLE", "tasks")
    monkeypatch.setenv("ATTEMPTS", "3")
    monkeypatch.setenv(
        "BATCH_RESOURCES", json.dumps({"training": {"queue": "gpu", "definition": "train:1"}})
    )

    def read():
        item = client.get_item(TableName="tasks", Key={"task_id": {"S": "task_1"}}).get("Item", {})
        return {name: value["S"] for name, value in item.items()}

    return read


def message(count=1):
    attributes = {"ApproximateReceiveCount": str(count)}
    return {"Records": [{"body": json.dumps(TASK), "attributes": attributes}]}


class Batch:
    def __init__(self):
        self.jobs = []

    def submit_job(self, **job):
        self.jobs.append(job)
        return {"jobId": "job-1"}


def test_a_message_becomes_one_batch_job(load, table):
    function = load("submit")
    function.batch = Batch()
    function.handler(message(), None)
    function.handler(message(2), None)  # SQS may deliver a message twice
    (job,) = function.batch.jobs
    assert (job["jobQueue"], job["jobDefinition"]) == ("gpu", "train:1")
    environment = {i["name"]: i["value"] for i in job["containerOverrides"]["environment"]}
    assert environment == {"TASK_ID": "task_1", "CONFIG_S3_PATH": TASK["config_s3_path"]}
    assert table()["status"] == "queued"
    assert (table()["job_id"], table()["user_id"]) == ("job-1", "7")


def test_a_task_fails_after_the_last_attempt(load, table):
    function = load("submit")
    function.batch = None  # every call fails
    for count, status in ((1, "queued"), (3, "failed")):
        with pytest.raises(AttributeError):
            function.handler(message(count), None)
        assert table()["status"] == status
    assert table()["reason"].startswith("Not submitted")


def event(status, **job):
    detail = {
        "jobId": "job-1",
        "status": status,
        "tags": {"sptcloud:task_id": "task_1"},
        "container": {
            "environment": [{"name": "CONFIG_S3_PATH", "value": TASK["config_s3_path"]}],
            **job.pop("container", {}),
        },
        **job,
    }
    body = {"detail-type": "Batch Job State Change", "detail": detail}
    return {"Records": [{"Sns": {"Message": json.dumps(body)}}]}


def test_status_follows_batch(load, table):
    function = load("status")
    function.instance_id = lambda arn: "i-1"
    function.handler(event("RUNNABLE"), None)
    assert table()["status"] == "queued"
    running = {"containerInstanceArn": "arn", "logStreamName": "training/default/1"}
    function.handler(event("RUNNING", startedAt=1767225600000, container=running), None)
    assert table()["status"] == "running"
    assert table()["started_time"] == "2026-01-01T00:00:00+00:00"
    assert (table()["instance_id"], table()["log_stream"]) == ("i-1", "training/default/1")
    function.handler(event("SUCCEEDED", stoppedAt=1767225660000), None)
    # This one arrives too late.
    function.handler(event("RUNNING"), None)
    assert table()["status"] == "finished"
    assert table()["result_s3_path"] == "s3://data/tasks/7/task_1/result.json"


def test_the_reason_of_a_failure_is_kept(load, table):
    load("status").handler(event("FAILED", statusReason="Essential container exited"), None)
    assert table()["status"] == "failed"
    assert table()["reason"] == "Essential container exited"


def test_the_program_says_why_it_failed(load, table, s3):
    body = json.dumps({"exit_code": 1, "problem": "MathWorks Licensing Error 15"})
    s3.put_object(Bucket="data", Key="tasks/7/task_1/result.json", Body=body)
    load("status").handler(event("FAILED", statusReason="Essential container exited"), None)
    assert table()["reason"] == "MathWorks Licensing Error 15"


def test_alarms_are_not_tasks(load, table):
    load("status").handler({"Records": [{"Sns": {"Message": '{"AlarmName": "x"}'}}]}, None)
    assert table() == {}
