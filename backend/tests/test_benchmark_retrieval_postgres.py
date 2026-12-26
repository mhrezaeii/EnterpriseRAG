import uuid

import pytest
from sqlalchemy import delete

from app.db.session import SessionFactory, engine
from app.models.identity import Tenant
from app.models.knowledge import Chunk, Collection, Document, DocumentVersion
from scripts.benchmark_retrieval import run_benchmark


@pytest.fixture(autouse=True)
async def dispose_database_pool_between_event_loops():
    yield
    await engine.dispose()


@pytest.mark.asyncio
async def test_live_benchmark_runs_against_permission_scoped_synthetic_postgres_data(monkeypatch) -> None:
    tenant_id = uuid.uuid4()
    async with SessionFactory() as session:
        session.add(Tenant(id=tenant_id, name="Benchmark smoke", slug=f"benchmark-{uuid.uuid4().hex}"))
        await session.flush()
        collection = Collection(tenant_id=tenant_id, name="Benchmark corpus", slug="benchmark-corpus")
        session.add(collection)
        await session.flush()
        document = Document(
            tenant_id=tenant_id,
            collection_id=collection.id,
            title="Retention policy",
            status="ready",
        )
        session.add(document)
        await session.flush()
        version = DocumentVersion(
            tenant_id=tenant_id,
            document_id=document.id,
            version_number=1,
            source_filename="retention-policy.txt",
            content_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
            storage_key=f"{tenant_id}/{uuid.uuid4()}.txt",
        )
        session.add(version)
        await session.flush()
        chunk_content = "The standard record retention period is thirty days."
        chunk = Chunk(
            tenant_id=tenant_id,
            collection_id=collection.id,
            document_id=document.id,
            version_id=version.id,
            chunk_index=0,
            content=chunk_content,
            page_start=1,
            page_end=1,
            section="Retention",
            start_char=0,
            end_char=len(chunk_content),
        )
        session.add(chunk)
        await session.commit()
        collection_id = collection.id
        chunk_id = chunk.id

    monkeypatch.setattr("app.scripts.benchmark_retrieval.get_embedding_provider", lambda: None)
    monkeypatch.setattr("app.scripts.benchmark_retrieval.get_reranker", lambda: None)
    try:
        report = await run_benchmark(
            [
                {
                    "query_id": "synthetic-retention-001",
                    "query": "retention period",
                    "tenant_id": str(tenant_id),
                    "collection_ids": [str(collection_id)],
                    "relevant_chunk_ids": [str(chunk_id)],
                }
            ],
            limit=5,
        )
        assert report["query_count"] == 1
        assert report["embedding_configured"] is False
        assert report["reranker_configured"] is False
        assert "lexical" in report["strategies"]
        assert report["cases"][0]["strategies"]["lexical"]["returned"] == 1
    finally:
        async with SessionFactory() as session:
            await session.execute(delete(Tenant).where(Tenant.id == tenant_id))
            await session.commit()
