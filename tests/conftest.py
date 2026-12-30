import importlib.util
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "compute"))


@pytest.fixture(autouse=True)
def account(monkeypatch):
    """An imitation of AWS in memory. Nothing in these tests reaches a real account."""
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        yield


@pytest.fixture
def s3():
    client = boto3.client("s3")
    client.create_bucket(Bucket="data")
    return client


@pytest.fixture
def load():
    """Loads a Lambda function. Both files are named index.py."""

    def load(name):
        path = ROOT / "orchestration" / name / "index.py"
        spec = importlib.util.spec_from_file_location(f"{name}_function", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    return load
