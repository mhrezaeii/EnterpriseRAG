import os
import uuid
from pathlib import Path

import boto3
import pytest
from botocore.exceptions import ClientError

from app.services.storage import S3CompatibleStorageAdapter


def test_s3_compatible_storage_round_trip_and_listing(tmp_path: Path) -> None:
    endpoint = os.getenv("S3_TEST_ENDPOINT_URL")
    access_key = os.getenv("S3_TEST_ACCESS_KEY")
    secret_key = os.getenv("S3_TEST_SECRET_KEY")
    bucket = os.getenv("S3_TEST_BUCKET")
    if not all((endpoint, access_key, secret_key, bucket)):
        pytest.skip("S3-compatible integration endpoint is not configured")

    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name="us-east-1",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
    )
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError:
        client.create_bucket(Bucket=bucket)

    storage = S3CompatibleStorageAdapter(
        bucket=bucket,
        endpoint_url=endpoint,
        region="us-east-1",
        access_key=access_key,
        secret_key=secret_key,
    )
    key = f"{uuid.uuid4()}/{uuid.uuid4()}.txt"
    destination = tmp_path / "download" / "object.txt"
    try:
        storage.put_bytes(key, b"minio integration payload")
        assert storage.exists(key)
        storage.download_to_path(key, destination)
        assert destination.read_bytes() == b"minio integration payload"
        listed = dict(storage.list_objects())
        assert key in listed
        assert listed[key].tzinfo is not None
    finally:
        storage.delete(key)
    assert not storage.exists(key)
