from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncSession


def retry_delay_seconds(attempt: int, *, base_seconds: int = 5, max_seconds: int = 300) -> int:
    if attempt < 1:
        raise ValueError("attempt must be at least 1")
    if base_seconds < 1 or max_seconds < base_seconds:
        raise ValueError("retry delay bounds are invalid")
    return min(base_seconds * (2 ** (attempt - 1)), max_seconds)


def resolve_storage_path(storage_root: Path, storage_key: str) -> Path:
    root = storage_root.resolve()
    candidate = (root / storage_key).resolve()
    if candidate == root or root not in candidate.parents:
        raise ValueError("Storage key resolves outside the configured storage directory")
    return candidate


async def claim_next_job(session: AsyncSession, worker_id: str, lease_seconds: int) -> str | None:
    """Atomically lease one available job; SKIP LOCKED allows multiple worker processes."""
    await session.execute(
        text(
            """
            WITH exhausted AS (
                UPDATE ingestion_jobs
                SET status = 'failed',
                    error_message = COALESCE(error_message, 'Worker lease expired after final attempt'),
                    finished_at = now(),
                    locked_until = NULL,
                    locked_by = NULL
                WHERE status = 'processing'
                  AND locked_until <= now()
                  AND attempts >= max_attempts
                RETURNING tenant_id, document_id
            )
            UPDATE documents
            SET status = 'failed'
            FROM exhausted
            WHERE documents.tenant_id = exhausted.tenant_id
              AND documents.id = exhausted.document_id
              AND documents.status <> 'deleted'
            """
        )
    )
    result = await session.execute(
        text(
            """
            WITH candidate AS (
                SELECT id
                FROM ingestion_jobs
                WHERE attempts < max_attempts
                  AND (
                    (status = 'queued' AND available_at <= now())
                    OR (status = 'processing' AND locked_until <= now())
                  )
                ORDER BY available_at ASC, created_at ASC
                FOR UPDATE SKIP LOCKED
                LIMIT 1
            )
            UPDATE ingestion_jobs AS job
            SET status = 'processing',
                attempts = job.attempts + 1,
                locked_until = now() + (:lease_seconds * interval '1 second'),
                locked_by = :worker_id,
                error_message = NULL
            FROM candidate
            WHERE job.id = candidate.id
            RETURNING job.id
            """
        ),
        {"worker_id": worker_id, "lease_seconds": lease_seconds},
    )
    job_id = result.scalar_one_or_none()
    await session.commit()
    return str(job_id) if job_id is not None else None


async def release_job_after_failure(
    session: AsyncSession,
    job_id,
    error: str,
    *,
    base_seconds: int = 5,
    max_seconds: int = 300,
    worker_id: str,
) -> None:
    from app.models.knowledge import Document, IngestionJob

    job = await session.get(IngestionJob, job_id)
    if job is None or job.status != "processing" or job.locked_by != worker_id:
        return

    now = datetime.now(timezone.utc)
    exhausted = job.attempts >= job.max_attempts
    values = {
        "status": "failed" if exhausted else "queued",
        "error_message": error[:2000],
        "locked_by": None,
        "locked_until": None,
        "finished_at": now if exhausted else None,
    }
    if not exhausted:
        values["available_at"] = now + timedelta(
            seconds=retry_delay_seconds(job.attempts, base_seconds=base_seconds, max_seconds=max_seconds)
        )

    result = await session.execute(
        update(IngestionJob)
        .where(
            IngestionJob.id == job_id,
            IngestionJob.status == "processing",
            IngestionJob.locked_by == worker_id,
        )
        .values(**values)
    )
    if result.rowcount == 1:
        job.status = "failed" if exhausted else "queued"
        job.error_message = error[:2000]
        job.locked_by = None
        job.locked_until = None
        job.finished_at = now if exhausted else None
        if not exhausted:
            job.available_at = values["available_at"]

        document_result = await session.execute(
            update(Document)
            .where(
                Document.id == job.document_id,
                Document.tenant_id == job.tenant_id,
                Document.status != "deleted",
            )
            .values(status="failed" if exhausted else "queued")
        )
        if document_result.rowcount == 1:
            document = await session.get(Document, job.document_id)
            if document is not None and document.status != "deleted":
                document.status = "failed" if exhausted else "queued"
    await session.commit()


async def renew_job_lease(
    session: AsyncSession,
    job_id,
    worker_id: str,
    lease_seconds: int,
) -> bool:
    """Extend a live lease only while this worker still owns the processing job."""
    if lease_seconds < 1:
        raise ValueError("lease_seconds must be at least 1")
    result = await session.execute(
        text(
            """
            UPDATE ingestion_jobs
            SET locked_until = now() + (:lease_seconds * interval '1 second')
            WHERE id = :job_id
              AND status = 'processing'
              AND locked_by = :worker_id
              AND locked_until > now()
            """
        ),
        {"job_id": job_id, "worker_id": worker_id, "lease_seconds": lease_seconds},
    )
    renewed = result.rowcount == 1
    await session.commit()
    return renewed
