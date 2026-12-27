import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.dependencies import TenantContext
from app.api.documents import download_document, preview_document
from app.main import app

client = TestClient(app)


@pytest.mark.parametrize("action", ["download", "preview"])
def test_document_source_endpoints_require_authentication(action: str) -> None:
    response = client.get(f"/api/v1/documents/{uuid.uuid4()}/{action}")
    assert response.status_code == 401


def _preview_context() -> TenantContext:
    return TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="member")


def _preview_records(filename: str = "policy.txt"):
    document = SimpleNamespace(id=uuid.uuid4(), collection_id=uuid.uuid4(), status="ready")
    version = SimpleNamespace(source_filename=filename, storage_key="opaque/storage-key")
    return document, version


class _MemoryStorage:
    def __init__(self, content: bytes | None = b"Policy text", error: Exception | None = None):
        self.content = content
        self.error = error
        self.path: Path | None = None
        self.download_calls = 0

    def download_to_path(self, storage_key: str, destination: Path) -> None:
        self.download_calls += 1
        self.path = Path(destination)
        if self.error is not None:
            raise self.error
        self.path.write_bytes(self.content or b"")


def _patch_preview_dependencies(monkeypatch, document, version, storage, *, allowed: bool = True):
    session = SimpleNamespace(scalar=AsyncMock(side_effect=[document, version]))
    permission_check = AsyncMock(return_value=allowed)
    monkeypatch.setattr("app.api.documents.has_collection_permission", permission_check)
    monkeypatch.setattr("app.api.documents.get_storage_adapter", lambda: storage)
    return session, permission_check


@pytest.mark.asyncio
async def test_preview_returns_plain_text_with_safe_headers_and_cleans_temp_file(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage(b"Internal policy text")
    session, permission_check = _patch_preview_dependencies(monkeypatch, document, version, storage)
    context = _preview_context()

    response = await preview_document(document.id, session, context)

    assert response.body == b"Internal policy text"
    assert response.media_type == "text/plain"
    assert response.headers["content-disposition"] == 'inline; filename="document-preview.txt"'
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "default-src 'none'; sandbox"
    assert response.headers["cache-control"] == "private, no-store"
    permission_check.assert_awaited_once_with(session, context, document.collection_id, "read")
    assert storage.download_calls == 1
    assert storage.path is not None and not storage.path.exists()


@pytest.mark.asyncio
async def test_preview_denies_member_without_collection_read_grant(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage()
    session, permission_check = _patch_preview_dependencies(monkeypatch, document, version, storage, allowed=False)
    context = _preview_context()

    with pytest.raises(HTTPException) as error:
        await preview_document(document.id, session, context)

    assert error.value.status_code == 404
    permission_check.assert_awaited_once_with(session, context, document.collection_id, "read")
    assert session.scalar.await_count == 1
    assert storage.download_calls == 0


@pytest.mark.asyncio
async def test_preview_rejects_non_text_documents_without_reading_storage(monkeypatch) -> None:
    document, version = _preview_records("confidential.pdf")
    storage = _MemoryStorage()
    session, _ = _patch_preview_dependencies(monkeypatch, document, version, storage)

    with pytest.raises(HTTPException) as error:
        await preview_document(document.id, session, _preview_context())

    assert error.value.status_code == 415
    assert storage.download_calls == 0


@pytest.mark.asyncio
async def test_preview_rejects_oversized_content_and_cleans_temp_file(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage(b"x" * (1_048_577))
    session, _ = _patch_preview_dependencies(monkeypatch, document, version, storage)

    with pytest.raises(HTTPException) as error:
        await preview_document(document.id, session, _preview_context())

    assert error.value.status_code == 413
    assert storage.path is not None and not storage.path.exists()


@pytest.mark.asyncio
async def test_preview_rejects_invalid_utf8_and_cleans_temp_file(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage(b"\\xff\\xfe")
    session, _ = _patch_preview_dependencies(monkeypatch, document, version, storage)

    with pytest.raises(HTTPException) as error:
        await preview_document(document.id, session, _preview_context())

    assert error.value.status_code == 415
    assert storage.path is not None and not storage.path.exists()


@pytest.mark.asyncio
async def test_preview_maps_storage_failure_and_cleans_temp_file(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage(error=RuntimeError("storage backend detail"))
    session, _ = _patch_preview_dependencies(monkeypatch, document, version, storage)

    with pytest.raises(HTTPException) as error:
        await preview_document(document.id, session, _preview_context())

    assert error.value.status_code == 503
    assert error.value.detail == "Document storage is temporarily unavailable"
    assert "storage backend detail" not in error.value.detail
    assert storage.path is not None and not storage.path.exists()


@pytest.mark.asyncio
async def test_preview_scopes_document_lookup_to_authenticated_tenant(monkeypatch) -> None:
    document_id = uuid.uuid4()
    context = _preview_context()
    session = SimpleNamespace(scalar=AsyncMock(return_value=None))
    permission_check = AsyncMock(return_value=True)
    storage = _MemoryStorage()
    monkeypatch.setattr("app.api.documents.has_collection_permission", permission_check)
    monkeypatch.setattr("app.api.documents.get_storage_adapter", lambda: storage)

    with pytest.raises(HTTPException) as error:
        await preview_document(document_id, session, context)

    assert error.value.status_code == 404
    statement = session.scalar.await_args.args[0]
    assert "documents.tenant_id" in str(statement)
    assert context.tenant_id in statement.compile().params.values()
    permission_check.assert_not_awaited()
    assert storage.download_calls == 0


@pytest.mark.asyncio
async def test_download_requires_collection_read_permission(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage()
    session, permission_check = _patch_preview_dependencies(monkeypatch, document, version, storage, allowed=False)

    with pytest.raises(HTTPException) as error:
        await download_document(document.id, session, _preview_context())

    assert error.value.status_code == 404
    permission_check.assert_awaited_once()
    assert session.scalar.await_count == 1
    assert storage.download_calls == 0


@pytest.mark.asyncio
async def test_download_returns_attachment_and_removes_temporary_file(monkeypatch) -> None:
    document, version = _preview_records()
    storage = _MemoryStorage(b"Original source bytes")
    session, permission_check = _patch_preview_dependencies(monkeypatch, document, version, storage)
    context = _preview_context()

    response = await download_document(document.id, session, context)

    assert response.media_type == "text/plain"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "default-src 'none'; sandbox"
    assert response.headers["cache-control"] == "private, no-store"
    assert "attachment" in response.headers["content-disposition"]
    assert "policy.txt" in response.headers["content-disposition"]
    permission_check.assert_awaited_once_with(session, context, document.collection_id, "read")
    assert storage.path is not None and storage.path.exists()
    assert response.background is not None
    await response.background()
    assert not storage.path.exists()


@pytest.mark.asyncio
async def test_json_preview_is_allowed_as_safe_plain_text(monkeypatch) -> None:
    document, version = _preview_records("company.json")
    storage = _MemoryStorage(b'{"company":{"name":"Dazho"}}')
    session, _ = _patch_preview_dependencies(monkeypatch, document, version, storage)

    response = await preview_document(document.id, session, _preview_context())

    assert response.body == b'{"company":{"name":"Dazho"}}'
    assert response.media_type == "text/plain"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "default-src 'none'; sandbox"
    assert storage.path is not None and not storage.path.exists()
