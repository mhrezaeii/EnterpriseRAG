import asyncio
import uuid

import pytest
from sqlalchemy import delete, select, text

from app.db.session import SessionFactory, engine
from app.models.identity import Tenant
from app.models.knowledge import Collection, Document, DocumentVersion, IngestionJob
from app.models.storage import StorageDeletion
from app.services.ingestion_queue import claim_next_job, release_job_after_failure, renew_job_lease


@pytest.fixture(autouse=True)
async def dispose_database_pool_between_event_loops():
    yield
    await engine.dispose()


async def seed_jobs(count: int) -> tuple[uuid.UUID, list[uuid.UUID]]:
    tenant_id = uuid.uuid4()
    job_ids = []
    async with SessionFactory() as session:
        tenant = Tenant(id=tenant_id, name="Queue integration", slug=f"queue-{uuid.uuid4().hex}")
        session.add(tenant)
        await session.flush()
        collection = Collection(tenant_id=tenant_id, name="Queue tests", slug="queue-tests")
        session.add(collection)
        await session.flush()
        for index in range(count):
            document = Document(
                tenant_id=tenant_id,
                collection_id=collection.id,
                title=f"Queue document {index}",
                status="queued",
            )
            session.add(document)
            await session.flush()
            job = IngestionJob(
                tenant_id=tenant_id,
                document_id=document.id,
                status="queued",
                max_attempts=3,
            )
            session.add(job)
            await session.flush()
            job_ids.append(job.id)
        await session.commit()
    return tenant_id, job_ids


async def cleanup_tenant(tenant_id: uuid.UUID) -> None:
    async with SessionFactory() as session:
        await session.execute(delete(StorageDeletion).where(StorageDeletion.tenant_id == tenant_id))
        await session.execute(text("DELETE FROM tenants WHERE id = :tenant_id"), {"tenant_id": tenant_id})
        await session.commit()


@pytest.mark.asyncio
async def test_postgres_workers_claim_distinct_jobs_concurrently() -> None:
    tenant_id, job_ids = await seed_jobs(2)
    try:

        async def claim(worker_id: str) -> str | None:
            async with SessionFactory() as session:
                return await claim_next_job(session, worker_id, 60)

        claimed = await asyncio.gather(claim("integration-worker-a"), claim("integration-worker-b"))
        assert all(claimed)
        assert len(set(claimed)) == 2
        assert set(claimed).issubset({str(job_id) for job_id in job_ids})
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_expired_lease_is_reclaimed_by_another_worker() -> None:
    tenant_id, job_ids = await seed_jobs(1)
    try:
        async with SessionFactory() as session:
            first_claim = await claim_next_job(session, "worker-before-crash", 60)
            assert first_claim == str(job_ids[0])
            await session.execute(
                text("UPDATE ingestion_jobs SET locked_until = now() - interval '1 second' WHERE id = :job_id"),
                {"job_id": job_ids[0]},
            )
            await session.commit()
        async with SessionFactory() as session:
            recovered = await claim_next_job(session, "worker-after-crash", 60)
            job = await session.get(IngestionJob, job_ids[0])
            assert recovered == str(job_ids[0])
            assert job is not None
            assert job.attempts == 2
            assert job.locked_by == "worker-after-crash"
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_lease_renewal_and_retry_persist() -> None:
    tenant_id, job_ids = await seed_jobs(1)
    try:
        async with SessionFactory() as session:
            claimed = await claim_next_job(session, "retry-worker", 60)
            assert claimed == str(job_ids[0])
            renewed = await renew_job_lease(session, job_ids[0], "retry-worker", 120)
            assert renewed is True
            await release_job_after_failure(
                session,
                job_ids[0],
                "temporary integration failure",
                base_seconds=30,
                worker_id="retry-worker",
            )
            job = await session.get(IngestionJob, job_ids[0])
            document = await session.scalar(select(Document).where(Document.id == job.document_id))
            assert job.status == "queued"
            assert job.error_message == "temporary integration failure"
            assert job.available_at is not None
            assert document is not None and document.status == "queued"
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_storage_deletion_outbox_removes_object_and_tombstone(monkeypatch) -> None:
    from app.services import ingestion_worker

    tenant_id, job_ids = await seed_jobs(1)
    document_id = None
    try:
        async with SessionFactory() as session:
            job = await session.get(IngestionJob, job_ids[0])
            document_id = job.document_id
            version = DocumentVersion(
                tenant_id=tenant_id,
                document_id=document_id,
                version_number=1,
                source_filename="source.txt",
                content_sha256="a" * 64,
                storage_key=f"{tenant_id}/source.txt",
            )
            session.add(version)
            await session.flush()
            session.add(
                StorageDeletion(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    storage_key=version.storage_key,
                )
            )
            await session.commit()

        deleted_keys = []

        class FakeStorage:
            def delete(self, storage_key: str) -> None:
                deleted_keys.append(storage_key)

        monkeypatch.setattr(ingestion_worker, "get_storage_adapter", lambda: FakeStorage())
        processed = await ingestion_worker.process_storage_deletion()

        assert processed is True
        assert deleted_keys == [f"{tenant_id}/source.txt"]
        async with SessionFactory() as session:
            assert await session.get(Document, document_id) is None
            deletion = await session.scalar(select(StorageDeletion).where(StorageDeletion.document_id == document_id))
            assert deletion is not None
            assert deletion.status == "completed"
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_stale_failure_handler_cannot_resurrect_deleted_document() -> None:
    tenant_id, job_ids = await seed_jobs(1)
    try:
        async with SessionFactory() as session:
            job = await session.get(IngestionJob, job_ids[0])
            claimed = await claim_next_job(session, "stale-worker", 60)
            assert claimed == str(job_ids[0])
            await session.execute(
                text("UPDATE documents SET status = 'deleted' WHERE id = :document_id"),
                {"document_id": job.document_id},
            )
            await session.execute(
                text(
                    "UPDATE ingestion_jobs SET status = 'failed', locked_by = NULL, locked_until = NULL WHERE id = :job_id"
                ),
                {"job_id": job_ids[0]},
            )
            await session.commit()

        async with SessionFactory() as session:
            await release_job_after_failure(
                session,
                job_ids[0],
                "late parser failure",
                worker_id="stale-worker",
            )
            document = await session.get(Document, job.document_id)
            current_job = await session.get(IngestionJob, job_ids[0])
            assert document is not None and document.status == "deleted"
            assert current_job is not None and current_job.status == "failed"
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_retention_tombstones_old_documents_and_queues_source_deletion() -> None:
    from datetime import datetime, timedelta, timezone
    from app.services.ingestion_worker import run_retention_once

    tenant_id, job_ids = await seed_jobs(1)
    try:
        async with SessionFactory() as session:
            job = await session.get(IngestionJob, job_ids[0])
            document = await session.get(Document, job.document_id)
            document.created_at = datetime.now(timezone.utc) - timedelta(days=10)
            completed_job = IngestionJob(
                tenant_id=tenant_id,
                document_id=document.id,
                status="completed",
                attempts=1,
                max_attempts=3,
            )
            session.add(completed_job)
            await session.flush()
            completed_job_id = completed_job.id
            key = f"{tenant_id}/{uuid.uuid4()}.txt"
            session.add(
                DocumentVersion(
                    tenant_id=tenant_id,
                    document_id=document.id,
                    version_number=1,
                    source_filename="expired.txt",
                    content_sha256="b" * 64,
                    storage_key=key,
                )
            )
            await session.commit()
            document_id = document.id
        assert await run_retention_once(7, batch_size=10) == 1
        async with SessionFactory() as session:
            document = await session.get(Document, document_id)
            job = await session.get(IngestionJob, job_ids[0])
            deletion = await session.scalar(select(StorageDeletion).where(StorageDeletion.document_id == document_id))
            assert document is not None and document.status == "deleted"
            assert job is not None and job.status == "failed"
            completed_job = await session.get(IngestionJob, completed_job_id)
            assert completed_job is not None and completed_job.status == "completed"
            assert deletion is not None and deletion.status == "queued"
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_orphan_reconciliation_only_enqueues_old_unreferenced_objects(monkeypatch) -> None:
    from datetime import datetime, timedelta, timezone
    from app.services import ingestion_worker

    tenant_id, job_ids = await seed_jobs(1)
    try:
        async with SessionFactory() as session:
            job = await session.get(IngestionJob, job_ids[0])
            session.add(
                DocumentVersion(
                    tenant_id=tenant_id,
                    document_id=job.document_id,
                    version_number=1,
                    source_filename="referenced.txt",
                    content_sha256="c" * 64,
                    storage_key=f"{tenant_id}/referenced.txt",
                )
            )
            await session.commit()

        class FakeStorage:
            def list_objects(self):
                return [
                    (f"{tenant_id}/orphan.txt", datetime.now(timezone.utc) - timedelta(days=2)),
                    (f"{tenant_id}/referenced.txt", datetime.now(timezone.utc) - timedelta(days=2)),
                    (f"{tenant_id}/recent.txt", datetime.now(timezone.utc)),
                ]

        monkeypatch.setattr(ingestion_worker, "get_storage_adapter", lambda: FakeStorage())
        inspected, candidates = await ingestion_worker.reconcile_orphaned_objects(
            grace_hours=24, enqueue_deletions=True, batch_size=20
        )
        assert inspected == 2
        assert candidates == 1
        async with SessionFactory() as session:
            orphan = await session.scalar(
                select(StorageDeletion).where(
                    StorageDeletion.tenant_id == tenant_id,
                    StorageDeletion.storage_key == f"{tenant_id}/orphan.txt",
                )
            )
            assert orphan is not None and orphan.document_id is None and orphan.status == "queued"
            assert (
                await session.scalar(
                    select(StorageDeletion.id).where(StorageDeletion.storage_key == f"{tenant_id}/referenced.txt")
                )
                is None
            )
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_concurrent_document_deletion_and_stale_ingestion_failure(monkeypatch) -> None:
    from app.services import ingestion_worker

    tenant_id, job_ids = await seed_jobs(1)
    key = f"{tenant_id}/{uuid.uuid4()}.txt"
    try:
        async with SessionFactory() as session:
            job = await session.get(IngestionJob, job_ids[0])
            document_id = job.document_id
            session.add(
                DocumentVersion(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    version_number=1,
                    source_filename="racing.txt",
                    content_sha256="d" * 64,
                    storage_key=key,
                )
            )
            session.add(
                StorageDeletion(
                    tenant_id=tenant_id,
                    document_id=document_id,
                    storage_key=key,
                )
            )
            await session.flush()
            await session.execute(
                text("UPDATE documents SET status = 'deleted' WHERE id = :id"),
                {"id": document_id},
            )
            await session.execute(
                text(
                    "UPDATE ingestion_jobs SET status = 'processing', attempts = 1, locked_by = 'late-worker', "
                    "locked_until = now() + interval '1 minute' WHERE id = :id"
                ),
                {"id": job_ids[0]},
            )
            await session.commit()

        class FakeStorage:
            def delete(self, storage_key: str) -> None:
                assert storage_key == key

        monkeypatch.setattr(ingestion_worker, "get_storage_adapter", lambda: FakeStorage())

        async def stale_failure() -> None:
            async with SessionFactory() as session:
                await release_job_after_failure(
                    session,
                    job_ids[0],
                    "late failure racing with deletion",
                    worker_id="late-worker",
                )

        await asyncio.gather(stale_failure(), ingestion_worker.process_storage_deletion())
        async with SessionFactory() as session:
            assert await session.get(Document, document_id) is None
            deletion = await session.scalar(
                select(StorageDeletion).where(
                    StorageDeletion.tenant_id == tenant_id,
                    StorageDeletion.storage_key == key,
                )
            )
            assert deletion is not None and deletion.status == "completed"
    finally:
        await cleanup_tenant(tenant_id)
