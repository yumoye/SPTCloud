"""Reads secrets from AWS Secrets Manager, with the role of the web instance."""

import json
import os

import boto3


def read_secret(name: str) -> dict:
    client = boto3.client("secretsmanager", region_name=os.getenv("AWS_REGION", "us-east-2"))
    return json.loads(client.get_secret_value(SecretId=name)["SecretString"])
