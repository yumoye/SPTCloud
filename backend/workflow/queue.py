"""Asynchronous submission: configuration to S3, task record to the database, message to SQS.

AWS Lambda reads the queue and submits the job to AWS Batch. Lambda also keeps the status of each
task in a DynamoDB table, from which this module updates the task records. See "orchestration".
"""

import json
import re
import uuid

from django.conf import settings
from django.utils.dateparse import parse_datetime

from accounts.models import Task

from . import aws, storage
from .errors import NotConfigured

# Words of AWS and MATLAB -> what the website says
REASONS = [
    (r"licens\w* (?:manager )?error[:\s]*-?(\d+)", r"MATLAB got no license (error \1)."),
    (r"licens\w* (?:checkout failed|(?:manager )?error)", "MATLAB got no license."),
    (r"OutOfMemory", "The task needed more memory than it has."),
    (r"^Host EC2", "AWS ended the instance before the task was finished."),
    (r"^Not submitted", "The task could not be submitted to AWS Batch."),
]
# What does not concern the user: names of AWS resources, accounts, addresses and folders
PRIVATE = [
    (r"\b(?:arn|s3|https?):\S+", "…"),
    (r"\b\d{12}\b", "…"),
    (r"\S+@\S+", "…"),
    (r"\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?\b", "…"),
    (r"\b(?:i|ip|vpc|subnet|sg|eni)-[0-9a-f][\w.-]*", "…"),
    # /opt/sptcloud/workspace/trainingdata/a.mat -> a.mat
    (r"(?<![\w.])/(?:[^\s/'\"]+/)*([^\s/'\"]*\w/?)", r"\1"),
]

CONFIG_FILES = {"simulation": "sim_params.json", "training": "training_params.json"}


def submit(user, task_type: str, config: dict) -> Task:
    if not settings.SQS_TASK_QUEUE_URL:
        raise NotConfigured("No task queue is configured (SQS_TASK_QUEUE_URL).")
    task_id = f"task_{uuid.uuid4().hex[:12]}"
    name = CONFIG_FILES.get(task_type, "config.json")
    path = storage.save_json(f"tasks/{user.id}/{task_id}/{name}", config)
    task = Task.objects.create(
        task_id=task_id, user=user, task_type=task_type, status="queued", config_s3_path=path
    )
    try:
        aws.client("sqs").send_message(
            QueueUrl=settings.SQS_TASK_QUEUE_URL,
            MessageBody=json.dumps(
                {
                    "task_id": task_id,
                    "user_id": user.id,
                    "task_type": task_type,
                    "config_s3_path": path,
                }
            ),
        )
    except Exception:
        # Without a message nothing would ever run, so the record must not say "queued".
        task.status = "failed"
        task.save(update_fields=["status"])
        raise
    return task


def public_reason(text: str | None) -> str | None:
    """Why a task failed, in one line that is safe to show. None if AWS knows no real reason."""
    if not text or "Essential container" in text:
        return None
    for pattern, message in REASONS:
        if match := re.search(pattern, text, re.IGNORECASE):
            return match.expand(message)
    for pattern, replacement in PRIVATE:
        text = re.sub(pattern, replacement, text)
    return text.strip()[:300]


def refresh(tasks: list[Task]) -> list[Task]:
    """Copy the status of the unfinished tasks from DynamoDB to the database.

    A failed task also gets the attribute "reason", which only DynamoDB keeps.
    """
    table = settings.DYNAMODB_TASK_TABLE
    states = {"queued", "running", "failed"}
    open_tasks = {task.task_id: task for task in tasks if task.status in states}
    if not table or not open_tasks:
        return tasks
    # At most 100 tasks, as many as the view returns
    answer = aws.client("dynamodb").batch_get_item(
        RequestItems={table: {"Keys": [{"task_id": {"S": task_id}} for task_id in open_tasks]}}
    )
    for item in answer["Responses"].get(table, []):
        values = {name: value["S"] for name, value in item.items()}
        task = open_tasks[values["task_id"]]
        task.reason = public_reason(values.get("reason"))
        if task.status == "failed":
            continue
        task.status = values["status"]
        for name in ("instance_id", "result_s3_path"):
            setattr(task, name, values.get(name))
        for name in ("started_time", "finished_time"):
            setattr(task, name, parse_datetime(values[name]) if name in values else None)
        task.save()
    return tasks
