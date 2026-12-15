import asyncio
import logging
import socket
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import delete, select, text, update

from app.core.config import get_settings
from app.db.session import SessionFactory, engine
from app.models.knowledge import Chunk, Document, DocumentVersion, IngestionJob
from app.models.storage import StorageDeletion
from app.services.chunking import chunk_segments
from app.services.document_parser import parse_document
from app.services.embedding_factory import get_embedding_provider
from app.services.embeddings import validate_embedding
from app.services.ingestion_queue import claim_next_job, release_job_after_failure, renew_job_lease
from app.services.storage import get_storage_adapter

logger = logging.getLogger("app.ingestion")
settings = get_settings()
WORKER_ID = f"{socket.gethostname()}-{uuid.uuid4().hex[:12]}"


async def process_job(job_id: str, lease_lost: asyncio.Event | None = None) -> None:
    async with SessionFactory() as session:
        job = await session.get(IngestionJob, uuid.UUID(job_id))
        if job is None or job.status != "processing" or job.locked_by != WORKER_ID:
            return
        document = await session.get(Document, job.document_id)
        version = await session.scalar(
            select(DocumentVersion).where(
                DocumentVersion.document_id == job.document_id,
                DocumentVersion.tenant_id == job.tenant_id,
            )
        )
        if document is None or document.status == "deleted" or version is None:
            await release_job_after_failure(
                session, job.id, "Document or document version is missing", worker_id=WORKER_ID
            )
            return
        try:
            storage = get_storage_adapter()
            with TemporaryDirectory(prefix="enterprise-rag-ingest-") as temp_dir:
                file_path = Path(temp_dir) / version.source_filename
                await asyncio.to_thread(storage.download_to_path, version.storage_key, file_path)
                extension = Path(version.source_filename).suffix.lower()
                normalized = await asyncio.to_thread(parse_document, file_path, extension, title=document.title)
            if lease_lost is not None and lease_lost.is_set():
                await session.rollback()
                return
            segments = normalized.to_text_segments()
            extracted = "\n".join(segment.text for segment in segments).strip()
            if not extracted:
                raise ValueError("No extractable text found; scanned PDFs require OCR, which is not enabled yet")
            chunks = chunk_segments(segments, chunk_size=1000, overlap=150)
            if not chunks:
                raise ValueError("Document produced no searchable chunks")
            provider = get_embedding_provider()
            embeddings = await provider.embed_documents([chunk.text for chunk in chunks]) if provider else []
            if provider and len(embeddings) != len(chunks):
                raise ValueError("Embedding provider returned a mismatched batch size")
            if lease_lost is not None and lease_lost.is_set():
                await session.rollback()
                return
            if provider:
                for embedding in embeddings:
                    validate_embedding(embedding, provider.dimensions)
            if lease_lost is not None and lease_lost.is_set():
                await session.rollback()
                return
            version.extracted_text = extracted
            version.normalized_content = normalized.to_dict()
            await session.execute(delete(Chunk).where(Chunk.version_id == version.id))
            session.add_all(
                [
                    Chunk(
                        tenant_id=document.tenant_id,
                        collection_id=document.collection_id,
                        document_id=document.id,
                        version_id=version.id,
                        chunk_index=chunk.chunk_index,
                        content=chunk.text,
                        page_start=chunk.page_start,
                        page_end=chunk.page_end,
                        section=chunk.section,
                        start_char=chunk.start_char,
                        end_char=chunk.end_char,
                        embedding=embeddings[index].vector if provider else None,
                        embedding_model=embeddings[index].model if provider else None,
                    )
                    for index, chunk in enumerate(chunks)
                ]
            )
            ready = await session.execute(
                update(Document)
                .where(
                    Document.id == document.id,
                    Document.tenant_id == document.tenant_id,
                    Document.status != "deleted",
                )
                .values(status="ready")
            )
            if ready.rowcount != 1:
                await session.rollback()
                return
            lease_result = await session.execute(
                text("""
                    UPDATE ingestion_jobs
                    SET status = 'completed', finished_at = :finished_at, error_message = NULL,
                        locked_until = NULL, locked_by = NULL
                    WHERE id = :job_id AND status = 'processing'
                      AND locked_by = :worker_id AND locked_until > now()
                """),
                {"job_id": uuid.UUID(job_id), "worker_id": WORKER_ID, "finished_at": datetime.now(timezone.utc)},
            )
            if lease_result.rowcount != 1:
                await session.rollback()
                logger.warning("ingestion_lease_lost", extra={"job_id": job_id, "worker_id": WORKER_ID})
                return
            await session.commit()
        except Exception as exc:
            await session.rollback()
            logger.exception("ingestion_job_failed", extra={"job_id": job_id, "worker_id": WORKER_ID})
            await release_job_after_failure(
                session,
                uuid.UUID(job_id),
                str(exc),
                base_seconds=settings.ingestion_retry_base_seconds,
                worker_id=WORKER_ID,
            )


async def maintain_job_lease(job_id: str, stop_event: asyncio.Event, lease_lost: asyncio.Event) -> None:
    interval = max(1, settings.ingestion_lease_seconds // 3)
    try:
        while True:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
                return
            except TimeoutError:
                pass
            async with SessionFactory() as session:
                renewed = await renew_job_lease(session, uuid.UUID(job_id), WORKER_ID, settings.ingestion_lease_seconds)
            if not renewed:
                lease_lost.set()
                logger.warning("ingestion_lease_lost", extra={"job_id": job_id, "worker_id": WORKER_ID})
                return
    except asyncio.CancelledError:
        raise
    except Exception:
        lease_lost.set()
        logger.exception("ingestion_lease_heartbeat_failed", extra={"job_id": job_id, "worker_id": WORKER_ID})


async def process_storage_deletion() -> bool:
    async with SessionFactory() as session:
        result = await session.execute(
            text("""
            WITH candidate AS (
                SELECT id FROM storage_deletions
                WHERE (status = 'queued' AND available_at <= now())
                   OR (status = 'processing' AND locked_until <= now())
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED LIMIT 1
            )
            UPDATE storage_deletions AS item
            SET status = 'processing', attempts = item.attempts + 1,
                locked_by = :worker_id, locked_until = now() + interval '2 minutes'
            FROM candidate WHERE item.id = candidate.id
            RETURNING item.id
        """),
            {"worker_id": WORKER_ID},
        )
        deletion_id = result.scalar_one_or_none()
        await session.commit()
    if deletion_id is None:
        return False

    async with SessionFactory() as session:
        item = await session.get(StorageDeletion, deletion_id)
        if item is None or item.locked_by != WORKER_ID:
            return True
        try:
            await asyncio.to_thread(get_storage_adapter().delete, item.storage_key)
            item.status = "completed"
            item.finished_at = datetime.now(timezone.utc)
            item.locked_by = None
            item.locked_until = None
            await session.flush()
            if item.document_id is not None:
                remaining = await session.scalar(
                    select(StorageDeletion.id)
                    .where(
                        StorageDeletion.document_id == item.document_id,
                        StorageDeletion.status != "completed",
                        StorageDeletion.id != item.id,
                    )
                    .limit(1)
                )
                if remaining is None:
                    await session.execute(
                        delete(Document).where(
                            Document.id == item.document_id,
                            Document.tenant_id == item.tenant_id,
                        )
                    )
            await session.commit()
        except Exception as exc:
            await session.rollback()
            current = await session.get(StorageDeletion, deletion_id)
            if current is not None:
                current.status = "queued"
                current.available_at = datetime.now(timezone.utc) + timedelta(
                    seconds=settings.storage_deletion_retry_seconds
                )
                current.error_message = str(exc)[:2000]
                current.locked_by = None
                current.locked_until = None
                await session.commit()
            logger.exception("storage_deletion_failed", extra={"deletion_id": str(deletion_id)})
    return True


async def finalize_deleted_documents() -> None:
    """Finish tombstones left behind by concurrent deletion workers or a prior crash."""
    async with SessionFactory() as session:
        await session.execute(
            text("""
            DELETE FROM documents AS document
            WHERE document.status = 'deleted'
              AND NOT EXISTS (
                  SELECT 1
                  FROM storage_deletions AS deletion
                  WHERE deletion.tenant_id = document.tenant_id
                    AND deletion.document_id = document.id
                    AND deletion.status <> 'completed'
              )
        """)
        )
        await session.commit()


async def run_retention_once(retention_days: int, batch_size: int = 100) -> int:
    if retention_days < 1 or batch_size < 1:
        raise ValueError("retention_days and batch_size must be positive")
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)
    count = 0
    async with SessionFactory() as session:
        docs = list(
            (
                await session.scalars(
                    select(Document)
                    .where(Document.status != "deleted", Document.created_at < cutoff)
                    .order_by(Document.created_at)
                    .with_for_update(skip_locked=True)
                    .limit(batch_size)
                )
            ).all()
        )
        for doc in docs:
            versions = list(
                (
                    await session.scalars(
                        select(DocumentVersion).where(
                            DocumentVersion.tenant_id == doc.tenant_id,
                            DocumentVersion.document_id == doc.id,
                        )
                    )
                ).all()
            )
            for version in versions:
                session.add(
                    StorageDeletion(
                        tenant_id=doc.tenant_id,
                        document_id=doc.id,
                        storage_key=version.storage_key,
                    )
                )
            await session.execute(
                update(IngestionJob)
                .where(
                    IngestionJob.tenant_id == doc.tenant_id,
                    IngestionJob.document_id == doc.id,
                    IngestionJob.status.in_(("queued", "processing")),
                )
                .values(
                    status="failed",
                    error_message="Document expired by retention policy",
                    finished_at=datetime.now(timezone.utc),
                    locked_by=None,
                    locked_until=None,
                )
            )
            await session.execute(
                delete(Chunk).where(
                    Chunk.tenant_id == doc.tenant_id,
                    Chunk.document_id == doc.id,
                )
            )
            if versions:
                doc.status = "deleted"
            else:
                await session.delete(doc)
            count += 1
        await session.commit()
    return count


async def reconcile_orphaned_objects(
    *, grace_hours: int, enqueue_deletions: bool, batch_size: int = 100
) -> tuple[int, int]:
    if grace_hours < 1 or batch_size < 1:
        raise ValueError("grace_hours and batch_size must be positive")
    cutoff = datetime.now(timezone.utc) - timedelta(hours=grace_hours)
    inspected = candidates = 0
    objects = await asyncio.to_thread(get_storage_adapter().list_objects)
    for key, modified in objects:
        if inspected >= batch_size:
            break
        if modified.tzinfo is None:
            modified = modified.replace(tzinfo=timezone.utc)
        if modified > cutoff:
            continue
        try:
            tenant_id = uuid.UUID(key.split("/", 1)[0])
        except (ValueError, IndexError):
            continue
        inspected += 1
        async with SessionFactory() as session:
            ref = await session.scalar(
                select(DocumentVersion.id)
                .where(DocumentVersion.tenant_id == tenant_id, DocumentVersion.storage_key == key)
                .limit(1)
            )
            queued = await session.scalar(
                select(StorageDeletion.id)
                .where(StorageDeletion.tenant_id == tenant_id, StorageDeletion.storage_key == key)
                .limit(1)
            )
            if ref is not None or queued is not None:
                continue
            candidates += 1
            if enqueue_deletions:
                session.add(StorageDeletion(tenant_id=tenant_id, document_id=None, storage_key=key))
                try:
                    await session.commit()
                except Exception:
                    await session.rollback()
                    logger.exception("orphan_deletion_enqueue_failed", extra={"storage_key": key})
    return inspected, candidates


async def run_storage_maintenance() -> None:
    if settings.document_retention_days is not None:
        count = await run_retention_once(settings.document_retention_days, settings.storage_maintenance_batch_size)
        if count:
            logger.info("retention_documents_tombstoned", extra={"count": count})
    inspected, candidates = await reconcile_orphaned_objects(
        grace_hours=settings.storage_orphan_grace_hours,
        enqueue_deletions=settings.storage_orphan_cleanup_enabled,
        batch_size=settings.storage_maintenance_batch_size,
    )
    if inspected or candidates:
        logger.info(
            "storage_orphan_scan_completed",
            extra={
                "inspected": inspected,
                "candidates": candidates,
                "deletions_enqueued": settings.storage_orphan_cleanup_enabled,
            },
        )


async def run_worker() -> None:
    logger.info("ingestion_worker_started", extra={"worker_id": WORKER_ID})
    last_maintenance = time.monotonic() - settings.storage_maintenance_interval_seconds
    try:
        while True:
            try:
                if await process_storage_deletion():
                    continue
                await finalize_deleted_documents()
                if time.monotonic() - last_maintenance >= settings.storage_maintenance_interval_seconds:
                    await run_storage_maintenance()
                    last_maintenance = time.monotonic()
                async with SessionFactory() as session:
                    job_id = await claim_next_job(session, WORKER_ID, settings.ingestion_lease_seconds)
                if job_id is None:
                    await asyncio.sleep(settings.ingestion_poll_interval_seconds)
                    continue
                stop_heartbeat, lease_lost = asyncio.Event(), asyncio.Event()
                heartbeat_task = asyncio.create_task(maintain_job_lease(job_id, stop_heartbeat, lease_lost))
                try:
                    await process_job(job_id, lease_lost)
                finally:
                    stop_heartbeat.set()
                    await heartbeat_task
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("ingestion_worker_iteration_failed", extra={"worker_id": WORKER_ID})
                await asyncio.sleep(settings.ingestion_poll_interval_seconds)
    finally:
        await engine.dispose()
        logger.info("ingestion_worker_stopped", extra={"worker_id": WORKER_ID})


if __name__ == "__main__":
    logging.basicConfig(level=settings.log_level)
    asyncio.run(run_worker())
