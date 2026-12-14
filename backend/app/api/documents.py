import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, accessible_collection_ids, get_tenant_context, has_collection_permission
from app.core.config import get_settings
from app.db.session import SessionFactory, get_session
from app.models.knowledge import Chunk, Collection, Document, DocumentVersion, IngestionJob
from app.schemas.documents import DocumentRead, DocumentUploadResponse, IngestionJobRead
from app.services.chunking import chunk_segments
from app.services.document_parser import CONTENT_TYPES, SUPPORTED_EXTENSIONS, parse_document
from app.services.embedding_factory import get_embedding_provider
from app.services.embeddings import validate_embedding

router = APIRouter(prefix="/documents", tags=["documents"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


async def process_ingestion(
    job_id: uuid.UUID, version_id: uuid.UUID, document_id: uuid.UUID, file_path: Path, extension: str
) -> None:
    async with SessionFactory() as session:
        job = await session.get(IngestionJob, job_id)
        document = await session.get(Document, document_id)
        version = await session.get(DocumentVersion, version_id)
        if job is None or document is None or version is None:
            return
        try:
            job.status = "processing"
            document.status = "processing"
            await session.commit()
            normalized = parse_document(file_path, extension, title=document.title)
            segments = normalized.to_text_segments()
            extracted = "\n".join(segment.text for segment in segments).strip()
            if not extracted:
                raise ValueError("No extractable text found; scanned PDFs require OCR, which is not enabled yet")
            version.extracted_text = extracted
            version.normalized_content = normalized.to_dict()
            chunks = chunk_segments(segments, chunk_size=1000, overlap=150)
            provider = get_embedding_provider()
            embeddings = await provider.embed_documents([chunk.text for chunk in chunks]) if provider else []
            if provider and len(embeddings) != len(chunks):
                raise ValueError("Embedding provider returned a mismatched batch size")
            if provider:
                for embedding in embeddings:
                    validate_embedding(embedding, provider.dimensions)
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
            job.status = "completed"
            job.finished_at = datetime.now(timezone.utc)
            await session.commit()
        except Exception as exc:
            await session.rollback()
            job = await session.get(IngestionJob, job_id)
            document = await session.get(Document, document_id)
            if job is not None:
                job.status = "failed"
                job.error_message = str(exc)[:2000]
                job.finished_at = datetime.now(timezone.utc)
            if document is not None:
                document.status = "failed"
            await session.commit()


@router.post("", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    background_tasks: BackgroundTasks,
    session: SessionDep,
    context: TenantDep,
    collection_id: uuid.UUID,
    file: UploadFile = File(...),
):
    collection = await session.scalar(
        select(Collection).where(Collection.id == collection_id, Collection.tenant_id == context.tenant_id)
    )
    if collection is None or not await has_collection_permission(session, context, collection_id, "write"):
        raise HTTPException(status_code=404, detail="Collection not found")

    filename = Path(file.filename or "upload").name
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Supported formats: PDF, DOCX, XLSX, TXT, Markdown")
    content_type = (file.content_type or "").lower()
    if content_type not in CONTENT_TYPES[extension]:
        raise HTTPException(status_code=415, detail="File extension and content type do not match")

    settings = get_settings()
    content = await file.read(settings.max_upload_bytes + 1)
    if not content:
        raise HTTPException(status_code=400, detail="Empty files are not allowed")
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="File exceeds the 10 MiB upload limit")
    if extension == ".pdf" and not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="Invalid PDF signature")
    if extension in {".docx", ".xlsx"} and not content.startswith(b"PK"):
        raise HTTPException(status_code=415, detail="Invalid DOCX container")

    digest = hashlib.sha256(content).hexdigest()
    duplicate = await session.scalar(
        select(DocumentVersion.id)
        .join(Document, Document.id == DocumentVersion.document_id)
        .where(
            DocumentVersion.tenant_id == context.tenant_id,
            DocumentVersion.content_sha256 == digest,
            Document.collection_id == collection_id,
            Document.status != "deleted",
        )
    )
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="This file already exists in the collection")

    document_id, version_id, job_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    storage_root = Path(settings.storage_path).resolve()
    tenant_dir = storage_root / str(context.tenant_id)
    tenant_dir.mkdir(parents=True, exist_ok=True)
    file_path = tenant_dir / f"{version_id}{extension}"
    file_path.write_bytes(content)
    try:
        document = Document(
            id=document_id,
            tenant_id=context.tenant_id,
            collection_id=collection_id,
            title=Path(filename).stem[:255],
            status="queued",
        )
        version = DocumentVersion(
            id=version_id,
            tenant_id=context.tenant_id,
            document_id=document_id,
            version_number=1,
            source_filename=filename[:255],
            content_sha256=digest,
            storage_key=str(file_path.relative_to(storage_root)),
        )
        job = IngestionJob(id=job_id, tenant_id=context.tenant_id, document_id=document_id, status="queued")
        session.add_all([document, version, job])
        await session.commit()
    except Exception:
        await session.rollback()
        file_path.unlink(missing_ok=True)
        raise

    background_tasks.add_task(process_ingestion, job_id, version_id, document_id, file_path, extension)
    await session.refresh(document)
    await session.refresh(job)
    return DocumentUploadResponse(document=document, job=job)


@router.get("", response_model=list[DocumentRead])
async def list_documents(session: SessionDep, context: TenantDep, collection_id: uuid.UUID | None = None):
    allowed_ids = await accessible_collection_ids(session, context)
    query = select(Document).where(
        Document.tenant_id == context.tenant_id,
        Document.collection_id.in_(allowed_ids),
        Document.status != "deleted",
    )
    if collection_id is not None:
        if collection_id not in allowed_ids:
            raise HTTPException(status_code=404, detail="Collection not found")
        query = query.where(Document.collection_id == collection_id)
    return list((await session.scalars(query.order_by(Document.created_at.desc()))).all())


@router.get("/jobs/{job_id}", response_model=IngestionJobRead)
async def get_ingestion_job(job_id: uuid.UUID, session: SessionDep, context: TenantDep):
    job = await session.scalar(
        select(IngestionJob)
        .join(Document, Document.id == IngestionJob.document_id)
        .where(
            IngestionJob.id == job_id,
            IngestionJob.tenant_id == context.tenant_id,
            Document.collection_id.in_(await accessible_collection_ids(session, context)),
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    return job
