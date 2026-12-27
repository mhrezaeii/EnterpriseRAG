import asyncio
import hashlib
import mimetypes
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from starlette.background import BackgroundTask
from fastapi.responses import FileResponse
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, accessible_collection_ids, get_tenant_context, has_collection_permission
from app.core.config import get_settings
from app.db.session import get_session
from app.models.audit import AuditEvent
from app.models.knowledge import Chunk, Collection, Document, DocumentVersion, IngestionJob
from app.models.storage import StorageDeletion
from app.schemas.documents import DocumentRead, DocumentUploadResponse, IngestionJobRead
from app.services.document_parser import CONTENT_TYPES, SUPPORTED_EXTENSIONS
from app.services.storage import get_storage_adapter

router = APIRouter(prefix="/documents", tags=["documents"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post("", response_model=DocumentUploadResponse, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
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
    if extension not in {".pdf", ".docx", ".xlsx", ".txt", ".md", ".markdown"}:
        raise HTTPException(status_code=415, detail="Supported formats: PDF, DOCX, XLSX, TXT, Markdown")
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=415, detail="Unsupported file extension")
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
        raise HTTPException(status_code=415, detail="Invalid DOCX/XLSX container")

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
    storage_key = f"{context.tenant_id}/{version_id}{extension}"
    storage = get_storage_adapter()
    await asyncio.to_thread(storage.put_bytes, storage_key, content)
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
            storage_key=storage_key,
        )
        job = IngestionJob(
            id=job_id,
            tenant_id=context.tenant_id,
            document_id=document_id,
            status="queued",
            max_attempts=settings.ingestion_max_attempts,
        )
        session.add_all([document, version, job])
        session.add(
            AuditEvent(
                tenant_id=context.tenant_id,
                actor_user_id=context.user_id,
                action="document.uploaded",
                resource_type="document",
                resource_id=str(document_id),
                details={"collection_id": str(collection_id), "version_id": str(version_id)},
            )
        )
        await session.commit()
    except Exception:
        await session.rollback()
        await __import__("asyncio").to_thread(storage.delete, storage_key)
        raise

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
            Document.status != "deleted",
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Ingestion job not found")
    return job


@router.get("/{document_id}/preview")
async def preview_document(document_id: uuid.UUID, session: SessionDep, context: TenantDep):
    document = await session.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == context.tenant_id,
            Document.status != "deleted",
        )
    )
    if document is None or not await has_collection_permission(session, context, document.collection_id, "read"):
        raise HTTPException(status_code=404, detail="Document not found")

    version = await session.scalar(
        select(DocumentVersion)
        .where(
            DocumentVersion.document_id == document.id,
            DocumentVersion.tenant_id == context.tenant_id,
        )
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Document source not found")

    extension = Path(version.source_filename).suffix.lower()
    if extension not in {".txt", ".md", ".markdown", ".json"}:
        raise HTTPException(
            status_code=415,
            detail="Inline preview is available only for plain-text, Markdown, and JSON documents",
        )

    handle = tempfile.NamedTemporaryFile(prefix="enterprise-rag-preview-", suffix=".txt", delete=False)
    temporary_path = Path(handle.name)
    handle.close()
    try:
        await asyncio.to_thread(get_storage_adapter().download_to_path, version.storage_key, temporary_path)
        if temporary_path.stat().st_size > 1_048_576:
            raise HTTPException(status_code=413, detail="Document exceeds the 1 MiB preview limit")
        try:
            content = temporary_path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=415, detail="Document is not valid UTF-8 text") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Document source not found") from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable") from exc
    finally:
        temporary_path.unlink(missing_ok=True)

    return Response(
        content=content,
        media_type="text/plain",
        headers={
            "Content-Disposition": 'inline; filename="document-preview.txt"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/{document_id}/download")
async def download_document(document_id: uuid.UUID, session: SessionDep, context: TenantDep):
    document = await session.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == context.tenant_id,
            Document.status != "deleted",
        )
    )
    if document is None or not await has_collection_permission(session, context, document.collection_id, "read"):
        raise HTTPException(status_code=404, detail="Document not found")

    version = await session.scalar(
        select(DocumentVersion)
        .where(
            DocumentVersion.document_id == document.id,
            DocumentVersion.tenant_id == context.tenant_id,
        )
        .order_by(DocumentVersion.version_number.desc())
        .limit(1)
    )
    if version is None:
        raise HTTPException(status_code=404, detail="Document source not found")

    suffix = Path(version.source_filename).suffix
    handle = tempfile.NamedTemporaryFile(prefix="enterprise-rag-download-", suffix=suffix, delete=False)
    temporary_path = Path(handle.name)
    handle.close()
    try:
        await asyncio.to_thread(get_storage_adapter().download_to_path, version.storage_key, temporary_path)
    except FileNotFoundError as exc:
        temporary_path.unlink(missing_ok=True)
        raise HTTPException(status_code=404, detail="Document source not found") from exc
    except Exception as exc:
        temporary_path.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail="Document storage is temporarily unavailable") from exc

    media_type = mimetypes.guess_type(version.source_filename)[0] or "application/octet-stream"
    return FileResponse(
        path=temporary_path,
        media_type=media_type,
        filename=Path(version.source_filename).name,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, no-store",
        },
        background=BackgroundTask(os.unlink, temporary_path),
    )


@router.delete("/{document_id}", status_code=status.HTTP_202_ACCEPTED)
async def delete_document(document_id: uuid.UUID, session: SessionDep, context: TenantDep):
    document = await session.scalar(
        select(Document).where(Document.id == document_id, Document.tenant_id == context.tenant_id)
    )
    if document is None or document.status == "deleted":
        raise HTTPException(status_code=404, detail="Document not found")
    if not await has_collection_permission(session, context, document.collection_id, "write"):
        raise HTTPException(status_code=404, detail="Document not found")

    versions = list(
        (
            await session.scalars(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == document.id,
                    DocumentVersion.tenant_id == context.tenant_id,
                )
            )
        ).all()
    )
    for version in versions:
        session.add(
            StorageDeletion(
                tenant_id=context.tenant_id,
                document_id=document.id,
                storage_key=version.storage_key,
            )
        )
    document.status = "deleted"
    await session.execute(
        update(IngestionJob)
        .where(IngestionJob.document_id == document.id, IngestionJob.tenant_id == context.tenant_id)
        .values(
            status="failed",
            error_message="Document deleted",
            finished_at=datetime.now(timezone.utc),
            locked_by=None,
            locked_until=None,
        )
    )
    await session.execute(delete(Chunk).where(Chunk.document_id == document.id, Chunk.tenant_id == context.tenant_id))
    await session.execute(
        delete(DocumentVersion).where(
            DocumentVersion.document_id == document.id,
            DocumentVersion.tenant_id == context.tenant_id,
        )
    )
    if not versions:
        await session.delete(document)
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="document.deleted",
            resource_type="document",
            resource_id=str(document.id),
            details={"collection_id": str(document.collection_id), "source_objects_queued": len(versions)},
        )
    )
    await session.commit()
    return {"status": "deletion_queued", "document_id": str(document.id), "storage_objects": len(versions)}
