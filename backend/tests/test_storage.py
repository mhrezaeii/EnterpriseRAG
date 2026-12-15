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


def test_local_storage_lists_objects_with_utc_mtime(tmp_path: Path) -> None:
    from datetime import timezone

    storage = LocalStorageAdapter(tmp_path)
    storage.put_bytes("tenant-a/version.txt", b"content")
    objects = storage.list_objects()
    assert len(objects) == 1
    assert objects[0][0] == "tenant-a/version.txt"
    assert objects[0][1].tzinfo == timezone.utc


def test_storage_maintenance_settings_are_safe_by_default() -> None:
    from app.core.config import Settings

    settings = Settings(_env_file=None)
    assert settings.document_retention_days is None
    assert settings.storage_orphan_cleanup_enabled is False
    assert settings.storage_orphan_grace_hours == 24
    assert settings.storage_maintenance_interval_seconds == 3600
    assert settings.storage_maintenance_batch_size == 100
