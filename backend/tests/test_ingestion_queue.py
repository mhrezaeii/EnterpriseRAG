import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
import uuid

import pytest

from app.services.ingestion_queue import (
    claim_next_job,
    release_job_after_failure,
    retry_delay_seconds,
    resolve_storage_path,
)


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


@pytest.mark.asyncio
async def test_claim_next_job_leases_one_job_with_skip_locked() -> None:
    job_id = uuid.uuid4()

    class Result:
        def scalar_one_or_none(self):
            return job_id

    class Session:
        def __init__(self):
            self.statements = []
            self.committed = False

        async def execute(self, statement, params=None):
            self.statements.append(str(statement))
            return Result()

        async def commit(self):
            self.committed = True

    session = Session()
    claimed = await claim_next_job(session, "worker-1", 900)

    assert claimed == str(job_id)
    assert session.committed is True
    assert "FOR UPDATE SKIP LOCKED" in session.statements[1]
    assert "locked_until" in session.statements[1]


@pytest.mark.asyncio
async def test_release_job_schedules_retry_and_requeues_document() -> None:
    job = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        attempts=2,
        max_attempts=5,
        error_message=None,
        locked_by="worker-1",
        locked_until=None,
        status="processing",
        available_at=None,
        finished_at=None,
    )
    document = SimpleNamespace(status="processing")

    class Result:
        rowcount = 1

    class Session:
        async def get(self, model, item_id):
            return job if model.__name__ == "IngestionJob" else document

        async def execute(self, statement):
            return Result()

        commit = AsyncMock()

    session = Session()
    await release_job_after_failure(session, job.id, "temporary failure", worker_id="worker-1")

    assert job.status == "queued"
    assert job.error_message == "temporary failure"
    assert job.locked_by is None
    assert job.available_at is not None
    assert document.status == "queued"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_release_job_marks_final_attempt_failed() -> None:
    job = SimpleNamespace(
        id=uuid.uuid4(),
        document_id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        attempts=5,
        max_attempts=5,
        error_message=None,
        locked_by="worker-1",
        locked_until=None,
        status="processing",
        available_at=None,
        finished_at=None,
    )
    document = SimpleNamespace(status="processing")

    class Session:
        async def get(self, model, item_id):
            return job if model.__name__ == "IngestionJob" else document

        async def execute(self, statement):
            return SimpleNamespace(rowcount=1)

        commit = AsyncMock()

    session = Session()
    await release_job_after_failure(session, job.id, "permanent failure", worker_id="worker-1")

    assert job.status == "failed"
    assert job.finished_at is not None
    assert document.status == "failed"
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_renew_job_lease_updates_only_owned_live_lease() -> None:
    from app.services.ingestion_queue import renew_job_lease

    class Result:
        rowcount = 1

    class Session:
        def __init__(self):
            self.statement = ""
            self.params = None
            self.committed = False

        async def execute(self, statement, params=None):
            self.statement = str(statement)
            self.params = params
            return Result()

        async def commit(self):
            self.committed = True

    session = Session()
    renewed = await renew_job_lease(session, uuid.uuid4(), "worker-1", 900)

    assert renewed is True
    assert "locked_by = :worker_id" in session.statement
    assert "locked_until > now()" in session.statement
    assert session.params["lease_seconds"] == 900
    assert session.committed is True


@pytest.mark.asyncio
async def test_renew_job_lease_rejects_lost_ownership() -> None:
    from app.services.ingestion_queue import renew_job_lease

    class Result:
        rowcount = 0

    class Session:
        async def execute(self, statement, params=None):
            return Result()

        commit = AsyncMock()

    session = Session()
    renewed = await renew_job_lease(session, uuid.uuid4(), "stale-worker", 900)

    assert renewed is False
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_renew_job_lease_rejects_non_positive_duration() -> None:
    from app.services.ingestion_queue import renew_job_lease

    class Session:
        async def execute(self, statement, params=None):
            raise AssertionError("database must not be queried")

    with pytest.raises(ValueError, match="lease_seconds"):
        await renew_job_lease(Session(), uuid.uuid4(), "worker-1", 0)


@pytest.mark.asyncio
async def test_worker_heartbeat_renews_lease_until_stopped(monkeypatch) -> None:
    from app.services import ingestion_worker

    stop_event = asyncio.Event()
    lease_lost = asyncio.Event()
    calls = []

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return None

    async def renew(session, job_id, worker_id, lease_seconds):
        calls.append((job_id, worker_id, lease_seconds))
        stop_event.set()
        return True

    monkeypatch.setattr(ingestion_worker.settings, "ingestion_lease_seconds", 1)
    monkeypatch.setattr(ingestion_worker, "SessionFactory", SessionContext)
    monkeypatch.setattr(ingestion_worker, "renew_job_lease", renew)

    await ingestion_worker.maintain_job_lease(str(uuid.uuid4()), stop_event, lease_lost)

    assert len(calls) == 1
    assert calls[0][2] == 1
    assert not lease_lost.is_set()


@pytest.mark.asyncio
async def test_worker_heartbeat_stops_when_lease_ownership_is_lost(monkeypatch) -> None:
    from app.services import ingestion_worker

    stop_event = asyncio.Event()
    lease_lost = asyncio.Event()

    class SessionContext:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *args):
            return None

    async def renew(session, job_id, worker_id, lease_seconds):
        return False

    monkeypatch.setattr(ingestion_worker.settings, "ingestion_lease_seconds", 1)
    monkeypatch.setattr(ingestion_worker, "SessionFactory", SessionContext)
    monkeypatch.setattr(ingestion_worker, "renew_job_lease", renew)

    await ingestion_worker.maintain_job_lease(str(uuid.uuid4()), stop_event, lease_lost)

    assert lease_lost.is_set()
