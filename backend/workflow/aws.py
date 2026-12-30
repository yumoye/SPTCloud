"""AWS clients. Credentials come from the instance role or the environment, never from code."""

from functools import lru_cache

import boto3
from botocore.config import Config
from django.conf import settings

_CONFIG = Config(connect_timeout=5, read_timeout=20, retries={"max_attempts": 3})


@lru_cache
def client(service: str):
    if service == "s3":
        # Presigned URLs must be signed for the bucket's own region.
        return boto3.client(
            "s3",
            region_name=settings.S3_REGION,
            endpoint_url=f"https://s3.{settings.S3_REGION}.amazonaws.com",
            config=_CONFIG.merge(Config(signature_version="s3v4")),
        )
    return boto3.client(service, region_name=settings.AWS_REGION, config=_CONFIG)
