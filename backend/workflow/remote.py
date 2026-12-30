"""Runs commands on the compute instance through AWS Systems Manager (SSM)."""

import base64
import gzip
import json
import shlex
import time
from functools import lru_cache
from pathlib import Path

from botocore.exceptions import ClientError
from django.conf import settings

from . import aws
from .errors import InstanceOff, NotConfigured, RemoteError, RemoteTimeout

TOOLS_DIR = Path(__file__).parent / "remote_tools"
_FINAL = {"Success", "Cancelled", "TimedOut", "Failed"}


def run_script(script: str, *, comment: str, timeout: float = 25) -> str:
    """Run a Bash script on the compute instance and return what it prints."""
    instance_id = settings.SPTNET["INSTANCE_ID"]
    if not instance_id:
        raise NotConfigured("No compute instance is configured (COMPUTE_INSTANCE_ID).")
    ssm = aws.client("ssm")
    try:
        command_id = ssm.send_command(
            InstanceIds=[instance_id],
            DocumentName="AWS-RunShellScript",
            # SSM uses /bin/sh unless the script names its own interpreter.
            Parameters={"commands": ["#!/bin/bash\nset -euo pipefail\n" + script]},
            TimeoutSeconds=60,
            Comment=comment[:100],
        )["Command"]["CommandId"]
    except ClientError as error:
        # SSM says this about an instance that is off, or whose agent is not up yet.
        if error.response["Error"]["Code"] == "InvalidInstanceId":
            raise InstanceOff from error
        raise

    deadline = time.monotonic() + timeout
    delay = 0.3
    while time.monotonic() < deadline:
        time.sleep(delay)
        delay = min(delay * 1.4, 2)
        try:
            result = ssm.get_command_invocation(CommandId=command_id, InstanceId=instance_id)
        except ClientError as error:
            if error.response["Error"]["Code"] == "InvocationDoesNotExist":
                continue  # SSM needs a moment to register the command
            raise
        if result["Status"] not in _FINAL:
            continue
        if result["Status"] != "Success":
            lines = (result.get("StandardErrorContent") or "").strip().splitlines()
            reason = lines[-1][:300] if lines else result["Status"]
            raise RemoteError(f"The compute instance reported an error: {reason}")
        return result.get("StandardOutputContent") or ""
    raise RemoteTimeout


@lru_cache
def _tool_source(name: str) -> str:
    return base64.b64encode(gzip.compress((TOOLS_DIR / name).read_bytes(), mtime=0)).decode()


def run_tool(name: str, arguments: dict, *, timeout: float = 25):
    """Run a file from remote_tools with Python on the compute instance.

    SSM returns at most 24,000 characters, so the tool compresses the JSON it prints.
    """
    python = shlex.quote(settings.SPTNET["PYTHON"])
    payload = base64.b64encode(json.dumps(arguments).encode()).decode()
    output = run_script(
        f"PY={python}\n"
        '[ -x "$PY" ] || PY="$(command -v python3)"\n'
        f'echo {_tool_source(name)} | base64 -d | gunzip | "$PY" - {payload}\n',
        comment=f"SPTCloud {name}",
        timeout=timeout,
    )
    try:
        result = json.loads(gzip.decompress(base64.b64decode(output.strip())))
    except (ValueError, OSError, EOFError) as error:
        raise RemoteError("The compute instance returned an unreadable answer.") from error
    if "error" in result:
        raise RemoteError(result["error"])
    return result["data"]
