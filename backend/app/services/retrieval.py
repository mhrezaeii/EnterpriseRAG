from dataclasses import dataclass
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.knowledge import Chunk


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    content: str
    score: float
    page_start: int | None
    page_end: int | None
    section: str | None


async def vector_search(
    session: AsyncSession,
    *,
    tenant_id: uuid.UUID,
    collection_ids: list[uuid.UUID],
    query_vector: list[float],
    limit: int = 20,
) -> list[RetrievedChunk]:
    if not collection_ids or limit <= 0:
        return []
    if len(query_vector) != 384:
        raise ValueError(f"Expected 384 embedding dimensions, got {len(query_vector)}")
    distance = Chunk.embedding.cosine_distance(query_vector)
    rows = (
        await session.execute(
            select(Chunk, distance.label("distance"))
            .where(Chunk.tenant_id == tenant_id, Chunk.collection_id.in_(collection_ids), Chunk.embedding.is_not(None))
            .order_by(distance)
            .limit(limit)
        )
    ).all()
    return [
        RetrievedChunk(c.id, c.document_id, c.content, 1.0 / (1.0 + float(d)), c.page_start, c.page_end, c.section)
        for c, d in rows
    ]


async def lexical_search(
    session: AsyncSession, *, tenant_id: uuid.UUID, collection_ids: list[uuid.UUID], query: str, limit: int = 20
) -> list[RetrievedChunk]:
    if not collection_ids or not query.strip() or limit <= 0:
        return []
    rank = func.ts_rank_cd(Chunk.search_vector, func.websearch_to_tsquery("simple", query))
    rows = (
        await session.execute(
            select(Chunk, rank.label("rank"))
            .where(
                Chunk.tenant_id == tenant_id,
                Chunk.collection_id.in_(collection_ids),
                Chunk.search_vector.op("@@")(func.websearch_to_tsquery("simple", query)),
            )
            .order_by(rank.desc())
            .limit(limit)
        )
    ).all()
    return [
        RetrievedChunk(c.id, c.document_id, c.content, float(score), c.page_start, c.page_end, c.section)
        for c, score in rows
    ]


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
        )
        for key in ordered
    ]
