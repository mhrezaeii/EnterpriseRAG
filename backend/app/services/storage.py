from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Protocol

import boto3
from botocore.config import Config as BotoConfig

from app.core.config import get_settings


def validate_storage_key(storage_key: str) -> str:
    if not storage_key or "\\" in storage_key:
        raise ValueError("Invalid storage key")
    key = PurePosixPath(storage_key)
    if key.is_absolute() or any(part in {"", ".", ".."} for part in key.parts):
        raise ValueError("Invalid storage key")
    return key.as_posix()


class StorageAdapter(Protocol):
    def put_bytes(self, storage_key: str, content: bytes) -> None: ...

    def download_to_path(self, storage_key: str, destination: Path) -> None: ...

    def delete(self, storage_key: str) -> None: ...

    def exists(self, storage_key: str) -> bool: ...

    def list_objects(self) -> list[tuple[str, datetime]]: ...


class LocalStorageAdapter:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, storage_key: str) -> Path:
        path = (self.root / validate_storage_key(storage_key)).resolve()
        if path == self.root or self.root not in path.parents:
            raise ValueError("Storage key resolves outside the configured storage directory")
        return path

    def put_bytes(self, storage_key: str, content: bytes) -> None:
        path = self._path(storage_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def download_to_path(self, storage_key: str, destination: Path) -> None:
        source = self._path(storage_key)
        if not source.is_file():
            raise FileNotFoundError("Stored document does not exist")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)

    def delete(self, storage_key: str) -> None:
        self._path(storage_key).unlink(missing_ok=True)

    def exists(self, storage_key: str) -> bool:
        return self._path(storage_key).is_file()

    def list_objects(self) -> list[tuple[str, datetime]]:
        result = []
        for path in self.root.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            resolved = path.resolve()
            if self.root not in resolved.parents:
                continue
            key = validate_storage_key(resolved.relative_to(self.root).as_posix())
            modified = datetime.fromtimestamp(resolved.stat().st_mtime, tz=timezone.utc)
            result.append((key, modified))
        return result


class S3CompatibleStorageAdapter:
    def __init__(
        self,
        *,
        bucket: str,
        endpoint_url: str | None,
        region: str,
        access_key: str | None,
        secret_key: str | None,
    ) -> None:
        if not bucket:
            raise ValueError("S3 storage bucket is required")
        self.bucket = bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            region_name=region,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=BotoConfig(s3={"addressing_style": "path"}, retries={"max_attempts": 4}),
        )

    def put_bytes(self, storage_key: str, content: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=validate_storage_key(storage_key), Body=content)

    def download_to_path(self, storage_key: str, destination: Path) -> None:
        destination.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, validate_storage_key(storage_key), str(destination))

    def delete(self, storage_key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=validate_storage_key(storage_key))

    def exists(self, storage_key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=validate_storage_key(storage_key))
            return True
        except ClientError as exc:
            if exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                return False
            raise

    def list_objects(self) -> list[tuple[str, datetime]]:
        result = []
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket):
            for item in page.get("Contents", []):
                modified = item.get("LastModified")
                if modified is not None:
                    result.append((validate_storage_key(item["Key"]), modified))
        return result


def get_storage_adapter() -> StorageAdapter:
    settings = get_settings()
    if settings.storage_backend == "local":
        return LocalStorageAdapter(Path(settings.storage_path))
    return S3CompatibleStorageAdapter(
        bucket=settings.storage_s3_bucket,
        endpoint_url=settings.storage_s3_endpoint_url,
        region=settings.storage_s3_region,
        access_key=settings.storage_s3_access_key,
        secret_key=settings.storage_s3_secret_key,
    )
