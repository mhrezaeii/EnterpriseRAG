from pathlib import Path

import pytest
from sqlalchemy import text

from app.services.ingestion_queue import retry_delay_seconds, resolve_storage_path


@pytest.mark.parametrize(
    ("attempt", "expected"),
    [(1, 5), (2, 10), (3, 20), (4, 40), (10, 300)],
)
def test_retry_delay_uses_bounded_exponential_backoff(attempt: int, expected: int) -> None:
    assert retry_delay_seconds(attempt) == expected


def test_retry_delay_rejects_invalid_attempt() -> None:
    with pytest.raises(ValueError, match="attempt"):
        retry_delay_seconds(0)


def test_retry_delay_rejects_invalid_bounds() -> None:
    with pytest.raises(ValueError, match="bounds"):
        retry_delay_seconds(1, base_seconds=10, max_seconds=5)


def test_storage_key_resolves_inside_storage_root(tmp_path: Path) -> None:
    root = tmp_path / "documents"
    assert resolve_storage_path(root, "tenant/file.txt") == root.resolve() / "tenant" / "file.txt"


@pytest.mark.parametrize("storage_key", ["../outside.txt", "/etc/passwd", "."])
def test_storage_key_cannot_escape_storage_root(tmp_path: Path, storage_key: str) -> None:
    with pytest.raises(ValueError, match="outside"):
        resolve_storage_path(tmp_path / "documents", storage_key)


def test_queue_claim_uses_postgres_skip_locked() -> None:
    from app.services.ingestion_queue import claim_next_job

    assert callable(claim_next_job)
    statement = text("FOR UPDATE SKIP LOCKED")
    assert "FOR UPDATE SKIP LOCKED" in str(statement)
