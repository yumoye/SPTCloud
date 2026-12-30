import logging

from botocore.exceptions import BotoCoreError, ClientError
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)


class NotConfigured(APIException):
    status_code = 503
    default_code = "not_configured"


class RemoteError(APIException):
    """The compute instance answered, but the operation did not succeed there."""

    status_code = 502
    default_code = "remote_error"


class RemoteTimeout(RemoteError):
    status_code = 504
    default_code = "remote_timeout"
    default_detail = "The compute instance did not answer in time."


class InstanceOff(NotConfigured):
    default_code = "instance_off"
    default_detail = "The GPU server is off, or it is still starting."


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"


def exception_handler(error, context):
    """Give every failure one shape: {"code", "message", "fields"?}."""
    if isinstance(error, ClientError | BotoCoreError):
        logger.error("AWS request failed: %s", error)
        code = "aws_error"
        if isinstance(error, ClientError):
            code = error.response.get("Error", {}).get("Code", code)
        return Response(
            {"code": "aws_error", "message": f"AWS did not accept the request ({code})."},
            status=502,
        )
    response = drf_exception_handler(error, context)
    if response is None:
        return None
    if response.status_code == 400 and isinstance(response.data, dict):
        fields = {
            key: value[0] if isinstance(value, list) and value else value
            for key, value in response.data.items()
        }
        response.data = {
            "code": "invalid",
            "message": "Check the highlighted parameters.",
            "fields": fields,
        }
        if set(fields) == {"detail"}:
            response.data = {"code": "invalid", "message": str(fields["detail"])}
        return response
    detail = getattr(error, "detail", "Request failed.")
    code = getattr(detail, "code", None) or "error"
    response.data = {"code": code, "message": str(detail)}
    return response
