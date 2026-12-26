from dataclasses import dataclass
import uuid

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import Chunk, Document, DocumentVersion


@dataclass(frozen=True, slots=True)
class RetrievalFilters:
    document_ids: tuple[uuid.UUID, ...] = ()
    source_filenames: tuple[str, ...] = ()
    sections: tuple[str, ...] = ()
    page_from: int | None = None
    page_to: int | None = None


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    content: str
    score: float
    page_start: int | None
    page_end: int | None
    section: str | None
    document_title: str | None = None
    source_filename: str | None = None


def _apply_scope_and_filters(
    statement, *, tenant_id: uuid.UUID, collection_ids: list[uuid.UUID], filters: RetrievalFilters | None
):
    statement = (
        statement.join(
            Document,
            and_(
                Document.id == Chunk.document_id,
                Document.tenant_id == Chunk.tenant_id,
            ),
        )
        .join(
            DocumentVersion,
            and_(
                DocumentVersion.id == Chunk.version_id,
                DocumentVersion.tenant_id == Chunk.tenant_id,
                DocumentVersion.document_id == Chunk.document_id,
            ),
        )
        .where(
            Chunk.tenant_id == tenant_id,
            Chunk.collection_id.in_(collection_ids),
            Document.status == "ready",
        )
    )
    if filters is None:
        return statement
    if filters.document_ids:
        statement = statement.where(Chunk.document_id.in_(filters.document_ids))
    if filters.source_filenames:
        filenames = [value.strip().lower() for value in filters.source_filenames]
        statement = statement.where(func.lower(DocumentVersion.source_filename).in_(filenames))
    if filters.sections:
        sections = [value.strip().lower() for value in filters.sections]
        statement = statement.where(func.lower(Chunk.section).in_(sections))
    if filters.page_from is not None:
        statement = statement.where(Chunk.page_end >= filters.page_from)
    if filters.page_to is not None:
        statement = statement.where(Chunk.page_start <= filters.page_to)
    return statement


async def vector_search(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    collection_ids: list[uuid.UUID],
    query_vector: list[float],
    limit: int = 20,
    filters: RetrievalFilters | None = None,
) -> list[RetrievedChunk]:
    if not collection_ids or limit <= 0:
        return []
    if len(query_vector) != 384:
        raise ValueError(f"Expected 384 embedding dimensions, got {len(query_vector)}")
    distance = Chunk.embedding.cosine_distance(query_vector)
    statement = select(
        Chunk,
        distance.label("distance"),
        Document.title,
        DocumentVersion.source_filename,
    )
    statement = _apply_scope_and_filters(
        statement, tenant_id=tenant_id, collection_ids=collection_ids, filters=filters
    ).where(Chunk.embedding.is_not(None))
    rows = (await session.execute(statement.order_by(distance).limit(limit))).all()
    return [
        RetrievedChunk(
            c.id,
            c.document_id,
            c.content,
            1.0 / (1.0 + float(distance_value)),
            c.page_start,
            c.page_end,
            c.section,
            title,
            source_filename,
        )
        for c, distance_value, title, source_filename in rows
    ]


async def lexical_search(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    collection_ids: list[uuid.UUID],
    query: str,
    limit: int = 20,
    filters: RetrievalFilters | None = None,
) -> list[RetrievedChunk]:
    if not collection_ids or not query.strip() or limit <= 0:
        return []
    query_expression = func.websearch_to_tsquery("simple", query)
    rank = func.ts_rank_cd(Chunk.search_vector, query_expression)
    statement = select(
        Chunk,
        rank.label("rank"),
        Document.title,
        DocumentVersion.source_filename,
    )
    statement = _apply_scope_and_filters(
        statement, tenant_id=tenant_id, collection_ids=collection_ids, filters=filters
    ).where(Chunk.search_vector.op("@@")(query_expression))
    rows = (await session.execute(statement.order_by(rank.desc()).limit(limit))).all()
    return [
        RetrievedChunk(
            c.id,
            c.document_id,
            c.content,
            float(score),
            c.page_start,
            c.page_end,
            c.section,
            title,
            source_filename,
        )
        for c, score, title, source_filename in rows
    ]


def rerank_chunks(candidates: list[RetrievedChunk], ranked_indices: list[int], limit: int) -> list[RetrievedChunk]:
    if limit <= 0 or not candidates:
        return []
    seen: set[int] = set()
    selected = []
    for index in ranked_indices:
        if index < 0 or index >= len(candidates) or index in seen:
            raise ValueError("Reranker returned an invalid or duplicate candidate index")
        seen.add(index)
        selected.append(candidates[index])
        if len(selected) >= limit:
            break
    return selected


def reciprocal_rank_fusion(*ranked_lists: list[RetrievedChunk], k: int = 60, limit: int = 20) -> list[RetrievedChunk]:
    """Fuse ranked result lists; scores are RRF scores, not calibrated probabilities."""
    if k <= 0 or limit <= 0:
        raise ValueError("k and limit must be positive")
    scores: dict[uuid.UUID, float] = {}
    items: dict[uuid.UUID, RetrievedChunk] = {}
    for ranked in ranked_lists:
        seen: set[uuid.UUID] = set()
        for rank, item in enumerate(ranked, start=1):
            if item.chunk_id in seen:
                continue
            seen.add(item.chunk_id)
            scores[item.chunk_id] = scores.get(item.chunk_id, 0.0) + 1.0 / (k + rank)
            items[item.chunk_id] = item
    ordered = sorted(scores, key=scores.get, reverse=True)[:limit]
    return [
        RetrievedChunk(
            items[key].chunk_id,
            items[key].document_id,
            items[key].content,
            scores[key],
            items[key].page_start,
            items[key].page_end,
            items[key].section,
            items[key].document_title,
            items[key].source_filename,
        )
        for key in ordered
    ]
