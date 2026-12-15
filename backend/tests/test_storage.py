from pathlib import Path

import pytest

from app.services.storage import LocalStorageAdapter, validate_storage_key


def test_local_storage_round_trip_and_idempotent_delete(tmp_path: Path) -> None:
    storage = LocalStorageAdapter(tmp_path)
    storage.put_bytes("tenant-a/documents/file.txt", b"private content")
    assert storage.exists("tenant-a/documents/file.txt")

    destination = tmp_path / "temporary" / "download.txt"
    storage.download_to_path("tenant-a/documents/file.txt", destination)
    assert destination.read_bytes() == b"private content"

    storage.delete("tenant-a/documents/file.txt")
    storage.delete("tenant-a/documents/file.txt")
    assert not storage.exists("tenant-a/documents/file.txt")


@pytest.mark.parametrize("key", ["../secret", "/absolute/file", "tenant/../../secret", "tenant\\secret"])
def test_storage_key_rejects_traversal(key: str) -> None:
    with pytest.raises(ValueError):
        validate_storage_key(key)


def test_storage_key_accepts_tenant_scoped_key() -> None:
    assert validate_storage_key("tenant-id/version-id.pdf") == "tenant-id/version-id.pdf"
