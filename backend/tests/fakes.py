"""Stand-ins for AWS. FakeSsm really runs each script with Bash, so the scripts are tested too."""

import io
import subprocess
from datetime import UTC, datetime
from uuid import uuid4

from botocore.exceptions import ClientError


class FakeSsm:
    def __init__(self):
        self.scripts = []
        self.results = {}

    def send_command(self, *, InstanceIds, DocumentName, Parameters, TimeoutSeconds, Comment):
        script = "\n".join(Parameters["commands"])
        self.scripts.append(script)
        done = subprocess.run(
            ["bash", "-s"], input=script, capture_output=True, text=True, timeout=60
        )
        command_id = str(uuid4())
        self.results[command_id] = {
            "Status": "Failed" if done.returncode else "Success",
            "StandardOutputContent": done.stdout[:24000],
            "StandardErrorContent": done.stderr[:8000],
        }
        return {"Command": {"CommandId": command_id}}

    def get_command_invocation(self, *, CommandId, InstanceId):
        return self.results[CommandId]


class FakeS3:
    """A bucket in a folder. Presigned upload URLs are file:// URLs, which curl can write."""

    def __init__(self, folder):
        self.folder = folder

    def _path(self, key):
        path = self.folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def generate_presigned_url(self, operation, Params, ExpiresIn):
        path = self._path(Params["Key"])
        return f"file://{path}" if operation == "put_object" else f"/fake-s3/{Params['Key']}"

    def head_object(self, Bucket, Key):
        if not self._path(Key).exists():
            raise ClientError({"Error": {"Code": "404"}}, "HeadObject")

    def list_objects_v2(self, Bucket, Prefix):
        folder = self._path(Prefix + "x").parent
        return {"Contents": [{"Key": Prefix + p.name} for p in folder.iterdir()]}

    def get_object(self, Bucket, Key):
        return {"Body": io.BytesIO(self._path(Key).read_bytes())}

    def put_object(self, Bucket, Key, Body, ContentType):
        self._path(Key).write_bytes(Body)


class FakeSqs:
    def __init__(self):
        self.messages = []

    def send_message(self, QueueUrl, MessageBody):
        self.messages.append(MessageBody)


class FakeDynamoDb:
    def __init__(self):
        self.items = {}

    def batch_get_item(self, RequestItems):
        ((table, request),) = RequestItems.items()
        names = [key["task_id"]["S"] for key in request["Keys"]]
        return {
            "Responses": {
                table: [
                    {key: {"S": value} for key, value in self.items[name].items()}
                    for name in names
                    if name in self.items
                ]
            }
        }


class FakeCloudWatch:
    def get_metric_data(self, MetricDataQueries, **_):
        now = datetime(2026, 1, 1, tzinfo=UTC)
        return {
            "MetricDataResults": [
                {"Id": query["Id"], "Timestamps": [now], "Values": [1.5]}
                for query in MetricDataQueries
            ]
        }


class FakeEc2:
    state = "running"

    def describe_instance_status(self, **_):
        return {"InstanceStatuses": [{"InstanceState": {"Name": self.state}}]}

    def start_instances(self, InstanceIds):
        self.state = "pending"
        return {"StartingInstances": [{"CurrentState": {"Name": self.state}}]}
