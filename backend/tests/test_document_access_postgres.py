import uuid
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import delete

from app.api.dependencies import TenantContext
from app.api.documents import download_document, preview_document
from app.db.session import SessionFactory, engine
from app.models.identity import Membership, Tenant, User
from app.models.knowledge import Collection, CollectionGrant, Document, DocumentVersion


@pytest.fixture(autouse=True)
async def dispose_database_pool_between_event_loops():
    yield
    await engine.dispose()


class FakeStorage:
    def download_to_path(self, storage_key: str, destination: Path) -> None:
        destination.write_text("Permission-cleared source text", encoding="utf-8")


async def seed_document(*, member: bool = False, grant: bool = False):
    tenant_id = uuid.uuid4()
    user_id = uuid.uuid4()
    document_id = uuid.uuid4()
    async with SessionFactory() as session:
        session.add(Tenant(id=tenant_id, name="Document access tests", slug=f"document-access-{uuid.uuid4().hex}"))
        await session.flush()
        collection = Collection(tenant_id=tenant_id, name="Access collection", slug="access-collection")
        session.add(collection)
        await session.flush()
        if member:
            user = User(
                id=user_id,
                email=f"{user_id.hex}@example.test",
                display_name="Access test user",
                password_hash="not-used-in-this-test",
            )
            session.add(user)
            session.add(Membership(tenant_id=tenant_id, user_id=user_id, role="member"))
            await session.flush()
            if grant:
                session.add(
                    CollectionGrant(
                        tenant_id=tenant_id,
                        collection_id=collection.id,
                        user_id=user_id,
                        permission="read",
                    )
                )
        document = Document(
            id=document_id,
            tenant_id=tenant_id,
            collection_id=collection.id,
            title="Access policy",
            status="ready",
        )
        session.add(document)
        await session.flush()
        session.add(
            DocumentVersion(
                tenant_id=tenant_id,
                document_id=document_id,
                version_number=1,
                source_filename="access-policy.txt",
                content_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                storage_key=f"{tenant_id}/{document_id}.txt",
            )
        )
        await session.commit()
        return tenant_id, user_id, document_id, collection.id


async def cleanup_tenant(tenant_id: uuid.UUID, user_id: uuid.UUID | None = None) -> None:
    async with SessionFactory() as session:
        await session.execute(delete(Tenant).where(Tenant.id == tenant_id))
        if user_id is not None:
            await session.execute(delete(User).where(User.id == user_id))
        await session.commit()


@pytest.mark.asyncio
async def test_postgres_preview_allows_member_with_read_grant(monkeypatch) -> None:
    tenant_id, user_id, document_id, _ = await seed_document(member=True, grant=True)
    monkeypatch.setattr("app.api.documents.get_storage_adapter", lambda: FakeStorage())
    try:
        async with SessionFactory() as session:
            response = await preview_document(
                document_id,
                session,
                TenantContext(tenant_id=tenant_id, user_id=user_id, role="member"),
            )
        assert response.body == b"Permission-cleared source text"
        assert response.headers["cache-control"] == "private, no-store"
    finally:
        await cleanup_tenant(tenant_id, user_id)


@pytest.mark.asyncio
async def test_postgres_preview_denies_member_without_read_grant(monkeypatch) -> None:
    tenant_id, user_id, document_id, _ = await seed_document(member=True, grant=False)
    monkeypatch.setattr("app.api.documents.get_storage_adapter", lambda: FakeStorage())
    try:
        async with SessionFactory() as session:
            with pytest.raises(HTTPException) as error:
                await preview_document(
                    document_id,
                    session,
                    TenantContext(tenant_id=tenant_id, user_id=user_id, role="member"),
                )
        assert error.value.status_code == 404
    finally:
        await cleanup_tenant(tenant_id, user_id)


@pytest.mark.asyncio
async def test_postgres_preview_and_download_deny_cross_tenant_document_ids(monkeypatch) -> None:
    tenant_id, _, document_id, _ = await seed_document()
    monkeypatch.setattr("app.api.documents.get_storage_adapter", lambda: FakeStorage())
    foreign_context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="admin")
    try:
        async with SessionFactory() as session:
            with pytest.raises(HTTPException) as preview_error:
                await preview_document(document_id, session, foreign_context)
            assert preview_error.value.status_code == 404
            with pytest.raises(HTTPException) as download_error:
                await download_document(document_id, session, foreign_context)
            assert download_error.value.status_code == 404
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_postgres_download_allows_member_with_read_grant_and_cleans_temp_file(monkeypatch) -> None:
    tenant_id, user_id, document_id, _ = await seed_document(member=True, grant=True)
    monkeypatch.setattr("app.api.documents.get_storage_adapter", lambda: FakeStorage())
    try:
        async with SessionFactory() as session:
            response = await download_document(
                document_id,
                session,
                TenantContext(tenant_id=tenant_id, user_id=user_id, role="member"),
            )
        assert response.headers["content-disposition"].startswith("attachment;")
        assert response.background is not None
        temporary_path = Path(response.path)
        assert temporary_path.exists()
        await response.background()
        assert not temporary_path.exists()
    finally:
        await cleanup_tenant(tenant_id, user_id)
