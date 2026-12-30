"""Task submission and dispatch: Amazon SQS -> AWS Lambda -> AWS Batch.

The Django backend puts a message into the queue. This function writes the task to the DynamoDB
table and submits the Batch job that belongs to its type.
"""

import json
import os
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

batch = boto3.client("batch")
dynamodb = boto3.client("dynamodb")

TABLE = os.environ["TASK_TABLE"]
# {"simulation": {"queue": "...", "definition": "..."}, ...}
RESOURCES = json.loads(os.environ["BATCH_RESOURCES"])
# Equal to maxReceiveCount of the queue
ATTEMPTS = int(os.environ["ATTEMPTS"])


def handler(event, context):
    for record in event["Records"]:
        task = json.loads(record["body"])
        try:
            submit(task)
        except Exception as error:
            # SQS delivers the message again. After the last time it goes to the dead-letter queue.
            if int(record["attributes"]["ApproximateReceiveCount"]) >= ATTEMPTS:
                update(task["task_id"], status="failed", reason=f"Not submitted: {error}"[:500])
            raise


def update(task_id, **values):
    names = {f"#{key}": key for key in values}
    dynamodb.update_item(
        TableName=TABLE,
        Key={"task_id": {"S": task_id}},
        UpdateExpression="SET " + ", ".join(f"#{key} = :{key}" for key in values),
        ExpressionAttributeNames=names,
        ExpressionAttributeValues={f":{key}": {"S": value} for key, value in values.items()},
    )


def submit(task):
    task_id, step = task["task_id"], task["task_type"]
    try:
        dynamodb.put_item(
            TableName=TABLE,
            Item={
                "task_id": {"S": task_id},
                "user_id": {"S": str(task["user_id"])},
                "task_type": {"S": step},
                "status": {"S": "queued"},
                "config_s3_path": {"S": task["config_s3_path"]},
                "created_time": {"S": datetime.now(UTC).isoformat()},
            },
            # SQS may deliver a message twice. A task that has a job is never submitted again.
            ConditionExpression="attribute_not_exists(job_id)",
        )
    except ClientError as error:
        if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
            print(f"{task_id} was submitted before")
            return
        raise
    job = batch.submit_job(
        jobName=f"{step}-{task_id}",
        jobQueue=RESOURCES[step]["queue"],
        jobDefinition=RESOURCES[step]["definition"],
        containerOverrides={
            "environment": [
                {"name": "TASK_ID", "value": task_id},
                {"name": "CONFIG_S3_PATH", "value": task["config_s3_path"]},
            ]
        },
        tags={"sptcloud:task_id": task_id},
    )
    update(task_id, job_id=job["jobId"])
    print(json.dumps({"task_id": task_id, "task_type": step, "job_id": job["jobId"]}))
