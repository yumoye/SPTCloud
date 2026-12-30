"""Data exchange through Amazon S3.

The compute instance uploads with presigned URLs and the browser downloads with presigned URLs,
so neither needs its own AWS credentials.
"""

import json

from botocore.exceptions import ClientError
from django.conf import settings

from . import aws
from .errors import NotConfigured

URL_LIFETIME = 3600


def bucket() -> str:
    if not settings.S3_BUCKET:
        raise NotConfigured("No storage bucket is configured (S3_BUCKET).")
    return settings.S3_BUCKET


def upload_url(key: str) -> str:
    return aws.client("s3").generate_presigned_url(
        "put_object", Params={"Bucket": bucket(), "Key": key}, ExpiresIn=URL_LIFETIME
    )


def download_url(key: str, content_type: str) -> str:
    return aws.client("s3").generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket(), "Key": key, "ResponseContentType": content_type},
        ExpiresIn=URL_LIFETIME,
    )


def exists(key: str) -> bool:
    try:
        aws.client("s3").head_object(Bucket=bucket(), Key=key)
    except ClientError as error:
        if error.response["Error"]["Code"] in {"404", "NoSuchKey", "NotFound"}:
            return False
        raise
    return True


def names(prefix: str) -> set[str]:
    answer = aws.client("s3").list_objects_v2(Bucket=bucket(), Prefix=prefix)
    return {item["Key"][len(prefix) :] for item in answer.get("Contents", [])}


def read(key: str) -> bytes:
    return aws.client("s3").get_object(Bucket=bucket(), Key=key)["Body"].read()


def save_json(key: str, content: dict) -> str:
    aws.client("s3").put_object(
        Bucket=bucket(),
        Key=key,
        Body=json.dumps(content, indent=2).encode(),
        ContentType="application/json",
    )
    return f"s3://{bucket()}/{key}"
