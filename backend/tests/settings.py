"""Settings for the tests: SQLite, and a compute instance simulated by this machine."""

import os

os.environ.update(
    DJANGO_DEBUG="1",
    DB_HOST="",
    COMPUTE_INSTANCE_ID="i-test",
    S3_BUCKET="test-bucket",
    SQS_TASK_QUEUE_URL="https://sqs.test/queue",
    DYNAMODB_TASK_TABLE="tasks",
    COGNITO_USER_POOL_ID="us-east-2_test",
    COGNITO_CLIENT_ID="test-client",
    TASK_RUNNER_EMAILS=" Ada@test.org, other@test.org",
)

from sptcloud.settings import *  # noqa: E402, F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
