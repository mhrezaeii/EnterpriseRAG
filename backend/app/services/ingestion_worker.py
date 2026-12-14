import asyncio
import logging
import socket
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import delete, select, text

from app.core.config import get_settings
from app.db.session import SessionFactory, engine
from app.models.knowledge import Chunk, Document, DocumentVersion, IngestionJob
from app.services.chunking import chunk_segments
from app.services.document_parser import parse_document
from app.services.embedding_factory import get_embedding_provider
from app.services.embeddings import validate_embedding
from app.services.ingestion_queue import (
    claim_next_job,
    release_job_after_failure,
    renew_job_lease,
    resolve_storage_path,
)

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
        if document is None or version is None:
            await release_job_after_failure(
                session, job.id, "Document or document version is missing", worker_id=WORKER_ID
            )
            return
        try:
            file_path = resolve_storage_path(Path(settings.storage_path), version.storage_key)
            extension = Path(version.source_filename).suffix.lower()
            if not file_path.is_file():
                raise FileNotFoundError("Uploaded source file is missing from persistent storage")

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
            document.status = "ready"
            await session.flush()
            lease_result = await session.execute(
                text(
                    """
                    UPDATE ingestion_jobs
                    SET status = 'completed',
                        finished_at = :finished_at,
                        error_message = NULL,
                        locked_until = NULL,
                        locked_by = NULL
                    WHERE id = :job_id
                      AND status = 'processing'
                      AND locked_by = :worker_id
                      AND locked_until > now()
                    """
                ),
                {
                    "job_id": uuid.UUID(job_id),
                    "worker_id": WORKER_ID,
                    "finished_at": datetime.now(timezone.utc),
                },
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



async def maintain_job_lease(
    job_id: str,
    stop_event: asyncio.Event,
    lease_lost: asyncio.Event,
) -> None:
    """Keep long-running ingestion jobs leased; stop processing if ownership is lost."""
    interval = max(1, settings.ingestion_lease_seconds // 3)
    try:
        while True:
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
                return
            except TimeoutError:
                pass
            async with SessionFactory() as session:
                renewed = await renew_job_lease(
                    session,
                    uuid.UUID(job_id),
                    WORKER_ID,
                    settings.ingestion_lease_seconds,
                )
            if not renewed:
                lease_lost.set()
                logger.warning("ingestion_lease_lost", extra={"job_id": job_id, "worker_id": WORKER_ID})
                return
    except asyncio.CancelledError:
        raise
    except Exception:
        lease_lost.set()
        logger.exception("ingestion_lease_heartbeat_failed", extra={"job_id": job_id, "worker_id": WORKER_ID})


async def run_worker() -> None:
    logger.info("ingestion_worker_started", extra={"worker_id": WORKER_ID})
    try:
        while True:
            try:
                async with SessionFactory() as session:
                    job_id = await claim_next_job(
                        session,
                        WORKER_ID,
                        settings.ingestion_lease_seconds,
                    )
                if job_id is None:
                    await asyncio.sleep(settings.ingestion_poll_interval_seconds)
                    continue
                stop_heartbeat = asyncio.Event()
                lease_lost = asyncio.Event()
                heartbeat_task = asyncio.create_task(
                    maintain_job_lease(job_id, stop_heartbeat, lease_lost)
                )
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
