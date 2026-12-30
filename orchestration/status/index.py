"""Task status management: AWS Batch -> Amazon EventBridge -> Amazon SNS -> AWS Lambda -> DynamoDB.

The Django backend reads the table when the web interface asks for the tasks.
"""

import json
import os
from datetime import UTC, datetime

import boto3
from botocore.exceptions import ClientError

dynamodb = boto3.client("dynamodb")
ecs = boto3.client("ecs")
s3 = boto3.client("s3")

TABLE = os.environ["TASK_TABLE"]
# The words of Batch -> the words of SPTCloud, and their order
STATUS = {
    "SUBMITTED": "queued",
    "PENDING": "queued",
    "RUNNABLE": "queued",
    "STARTING": "queued",
    "RUNNING": "running",
    "SUCCEEDED": "finished",
    "FAILED": "failed",
}
EARLIER = {"queued": [], "running": ["queued"]}


def handler(event, context):
    for record in event["Records"]:
        message = json.loads(record["Sns"]["Message"])
        if message.get("detail-type") == "Batch Job State Change":
            save(message["detail"])


def time(milliseconds):
    return datetime.fromtimestamp(milliseconds / 1000, UTC).isoformat()


def instance_id(container_instance):
    """arn:aws:ecs:<region>:<account>:container-instance/<cluster>/<id> -> i-..."""
    try:
        cluster = container_instance.split("/")[1]
        answer = ecs.describe_container_instances(
            cluster=cluster, containerInstances=[container_instance]
        )
        return answer["containerInstances"][0]["ec2InstanceId"]
    except (ClientError, IndexError, KeyError) as error:
        print(f"The instance of {container_instance} is unknown: {error}")
        return None


def problem(environment):
    """What compute/run_task.py wrote about a program that failed, or None."""
    try:
        bucket, _, config = environment["CONFIG_S3_PATH"].removeprefix("s3://").partition("/")
        key = f"{config.rpartition('/')[0]}/result.json"
        answer = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(answer["Body"].read()).get("problem")
    except (ClientError, KeyError, ValueError) as error:
        print(f"There is no result file: {error}")  # the container ended before it could write one
        return None


def save(job):
    container = job.get("container", {})
    environment = {item["name"]: item["value"] for item in container.get("environment", [])}
    task_id = job.get("tags", {}).get("sptcloud:task_id") or environment.get("TASK_ID")
    if not task_id:
        return
    status = STATUS[job["status"]]
    values = {"status": status, "job_id": job["jobId"]}
    if "startedAt" in job:
        values["started_time"] = time(job["startedAt"])
    if "stoppedAt" in job:
        values["finished_time"] = time(job["stoppedAt"])
    if "logStreamName" in container:
        values["log_stream"] = container["logStreamName"]
    if status == "running" and "containerInstanceArn" in container:
        values["instance_id"] = instance_id(container["containerInstanceArn"])
    if status == "finished":
        # compute/run_task.py lists the files of the result here.
        folder = environment["CONFIG_S3_PATH"].rpartition("/")[0]
        values["result_s3_path"] = f"{folder}/result.json"
    if status == "failed":
        reason = container.get("reason") or job.get("statusReason")
        values["reason"] = problem(environment) or reason
    values = {key: value for key, value in values.items() if value}

    request = {
        "TableName": TABLE,
        "Key": {"task_id": {"S": task_id}},
        "UpdateExpression": "SET " + ", ".join(f"#{key} = :{key}" for key in values),
        "ExpressionAttributeNames": {f"#{key}": key for key in values},
        "ExpressionAttributeValues": {f":{key}": {"S": value} for key, value in values.items()},
    }
    # Events can arrive in the wrong order, and an older one must not replace a newer one.
    # A job that Batch starts again returns to "queued", which the table does not show.
    allowed = [status, *EARLIER.get(status, ["queued", "running"])]
    names = [f":allowed{i}" for i in range(len(allowed))]
    request["ConditionExpression"] = (
        f"attribute_not_exists(#status) OR #status IN ({', '.join(names)})"
    )
    for name, value in zip(names, allowed, strict=True):
        request["ExpressionAttributeValues"][name] = {"S": value}
    try:
        dynamodb.update_item(**request)
    except ClientError as error:
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        print(f"{task_id}: {status} arrived too late")
