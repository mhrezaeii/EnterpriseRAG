import uuid

import pytest
from sqlalchemy import delete

from app.db.session import SessionFactory, engine
from app.models.identity import Tenant
from app.models.knowledge import Chunk, Collection, Document, DocumentVersion
from app.services.retrieval import RetrievalFilters, lexical_search, vector_search


@pytest.fixture(autouse=True)
async def dispose_database_pool_between_event_loops():
    yield
    await engine.dispose()


async def seed_retrieval_data():
    tenant_id = uuid.uuid4()
    async with SessionFactory() as session:
        tenant = Tenant(
            id=tenant_id,
            name="Retrieval integration",
            slug=f"retrieval-{uuid.uuid4().hex}",
        )
        session.add(tenant)
        await session.flush()
        collection = Collection(
            tenant_id=tenant_id,
            name="Retrieval tests",
            slug="retrieval-tests",
        )
        session.add(collection)
        await session.flush()

        ready_document = Document(
            tenant_id=tenant_id,
            collection_id=collection.id,
            title="Security policy",
            status="ready",
        )
        queued_document = Document(
            tenant_id=tenant_id,
            collection_id=collection.id,
            title="Queued policy",
            status="queued",
        )
        session.add_all([ready_document, queued_document])
        await session.flush()

        ready_version = DocumentVersion(
            tenant_id=tenant_id,
            document_id=ready_document.id,
            version_number=1,
            source_filename="Policy.TXT",
            content_sha256="a" * 64,
            storage_key=f"{tenant_id}/{uuid.uuid4()}.txt",
        )
        queued_version = DocumentVersion(
            tenant_id=tenant_id,
            document_id=queued_document.id,
            version_number=1,
            source_filename="queued.txt",
            content_sha256="b" * 64,
            storage_key=f"{tenant_id}/{uuid.uuid4()}.txt",
        )
        session.add_all([ready_version, queued_version])
        await session.flush()

        matching_content = "Security policy defines access control requirements."
        session.add_all(
            [
                Chunk(
                    tenant_id=tenant_id,
                    collection_id=collection.id,
                    document_id=ready_document.id,
                    version_id=ready_version.id,
                    chunk_index=0,
                    content=matching_content,
                    page_start=2,
                    page_end=3,
                    section="Access",
                    start_char=0,
                    end_char=len(matching_content),
                    embedding=[0.1] * 384,
                    embedding_model="integration-test",
                ),
                Chunk(
                    tenant_id=tenant_id,
                    collection_id=collection.id,
                    document_id=ready_document.id,
                    version_id=ready_version.id,
                    chunk_index=1,
                    content=matching_content,
                    page_start=1,
                    page_end=1,
                    section="Overview",
                    start_char=0,
                    end_char=len(matching_content),
                    embedding=[0.2] * 384,
                    embedding_model="integration-test",
                ),
                Chunk(
                    tenant_id=tenant_id,
                    collection_id=collection.id,
                    document_id=queued_document.id,
                    version_id=queued_version.id,
                    chunk_index=0,
                    content=matching_content,
                    page_start=2,
                    page_end=3,
                    section="Access",
                    start_char=0,
                    end_char=len(matching_content),
                    embedding=[0.3] * 384,
                    embedding_model="integration-test",
                ),
            ]
        )
        await session.commit()
        return tenant_id, collection.id, ready_document.id


async def cleanup_tenant(tenant_id: uuid.UUID) -> None:
    async with SessionFactory() as session:
        await session.execute(delete(Tenant).where(Tenant.id == tenant_id))
        await session.commit()


@pytest.mark.asyncio
async def test_retrieval_applies_metadata_filters_and_excludes_non_ready_documents() -> None:
    tenant_id, collection_id, ready_document_id = await seed_retrieval_data()
    filters = RetrievalFilters(
        document_ids=(ready_document_id,),
        source_filenames=("policy.txt",),
        sections=("access",),
        page_from=2,
        page_to=3,
    )
    try:
        async with SessionFactory() as session:
            lexical = await lexical_search(
                session,
                tenant_id=tenant_id,
                collection_ids=[collection_id],
                query="security policy",
                filters=filters,
            )
            vector = await vector_search(
                session,
                tenant_id=tenant_id,
                collection_ids=[collection_id],
                query_vector=[0.1] * 384,
                filters=filters,
            )
            unfiltered = await lexical_search(
                session,
                tenant_id=tenant_id,
                collection_ids=[collection_id],
                query="security policy",
            )

        assert len(lexical) == 1
        assert lexical[0].document_id == ready_document_id
        assert lexical[0].document_title == "Security policy"
        assert lexical[0].source_filename == "Policy.TXT"
        assert lexical[0].section == "Access"
        assert len(vector) == 1
        assert vector[0].document_id == ready_document_id
        assert len(unfiltered) == 2
        assert all(item.document_id == ready_document_id for item in unfiltered)
    finally:
        await cleanup_tenant(tenant_id)


@pytest.mark.asyncio
async def test_retrieval_never_searches_outside_the_requested_tenant_or_collection() -> None:
    tenant_id, collection_id, _ = await seed_retrieval_data()
    try:
        async with SessionFactory() as session:
            wrong_tenant = await lexical_search(
                session,
                tenant_id=uuid.uuid4(),
                collection_ids=[collection_id],
                query="security policy",
            )
            wrong_collection = await vector_search(
                session,
                tenant_id=tenant_id,
                collection_ids=[uuid.uuid4()],
                query_vector=[0.1] * 384,
            )
        assert wrong_tenant == []
        assert wrong_collection == []
    finally:
        await cleanup_tenant(tenant_id)
