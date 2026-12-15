import logging
from time import perf_counter
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, accessible_collection_ids, get_tenant_context
from app.db.session import get_session
from app.models.knowledge import Collection
from app.schemas.search import SearchDiagnostics, SearchHit, SearchRequest, SearchResponse
from app.services.embedding_factory import get_embedding_provider
from app.services.embeddings import validate_embedding
from app.services.reranker_factory import get_reranker
from app.services.retrieval import (
    RetrievalFilters,
    lexical_search,
    reciprocal_rank_fusion,
    rerank_chunks,
    vector_search,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/search", tags=["search"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


def _retrieval_filters(payload: SearchRequest) -> RetrievalFilters | None:
    filters = payload.filters
    if filters is None:
        return None
    return RetrievalFilters(
        document_ids=tuple(filters.document_ids or ()),
        source_filenames=tuple(filters.source_filenames or ()),
        sections=tuple(filters.sections or ()),
        page_from=filters.page_from,
        page_to=filters.page_to,
    )


def _filters_applied(filters: RetrievalFilters | None) -> bool:
    return filters is not None and any(
        (
            filters.document_ids,
            filters.source_filenames,
            filters.sections,
            filters.page_from is not None,
            filters.page_to is not None,
        )
    )


@router.post("", response_model=SearchResponse)
async def search(payload: SearchRequest, session: SessionDep, context: TenantDep) -> SearchResponse:
    started = perf_counter()
    allowed_ids = await accessible_collection_ids(session, context)
    collections = list(
        (
            await session.scalars(
                select(Collection.id).where(
                    Collection.tenant_id == context.tenant_id,
                    Collection.id.in_(payload.collection_ids),
                    Collection.id.in_(allowed_ids),
                )
            )
        ).all()
    )
    if len(collections) != len(set(payload.collection_ids)):
        raise HTTPException(status_code=404, detail="One or more collections were not found")

    filters = _retrieval_filters(payload)
    lexical_started = perf_counter()
    lexical = await lexical_search(
        session,
        tenant_id=context.tenant_id,
        collection_ids=collections,
        query=payload.query,
        limit=payload.limit * 3,
        filters=filters,
    )
    lexical_ms = (perf_counter() - lexical_started) * 1000

    provider = get_embedding_provider()
    embedding_ms = vector_ms = fusion_ms = rerank_ms = 0.0
    vector = []
    if provider is None:
        candidates = lexical
        mode = "lexical"
    else:
        try:
            embedding_started = perf_counter()
            query_embedding = await provider.embed_query(payload.query)
            validate_embedding(query_embedding, provider.dimensions)
            embedding_ms = (perf_counter() - embedding_started) * 1000

            vector_started = perf_counter()
            vector = await vector_search(
                session,
                tenant_id=context.tenant_id,
                collection_ids=collections,
                query_vector=query_embedding.vector,
                limit=payload.limit * 3,
                filters=filters,
            )
            vector_ms = (perf_counter() - vector_started) * 1000

            fusion_started = perf_counter()
            candidates = reciprocal_rank_fusion(vector, lexical, limit=payload.limit * 3)
            fusion_ms = (perf_counter() - fusion_started) * 1000
            mode = "hybrid"
        except Exception as exc:
            logger.warning(
                "search_embedding_or_vector_failed",
                extra={"mode": "hybrid", "collection_scope_size": len(collections)},
                exc_info=True,
            )
            raise HTTPException(
                status_code=503, detail="Embedding provider is unavailable or returned invalid data"
            ) from exc

    results = candidates[: payload.limit]
    reranked = False
    try:
        reranker = get_reranker()
        if reranker is not None and candidates:
            rerank_started = perf_counter()
            ranked = await reranker.rerank(
                query=payload.query,
                documents=[item.content for item in candidates],
                top_n=payload.limit,
            )
            rerank_ms = (perf_counter() - rerank_started) * 1000
            if ranked:
                results = rerank_chunks(candidates, [item.index for item in ranked], payload.limit)
                reranked = bool(results)
    except Exception:
        # Reranking is an optional quality layer; preserve the retrieval/RRF result on failure.
        logger.warning(
            "reranker_failed_using_retrieval_fallback",
            extra={"candidate_count": len(candidates)},
            exc_info=True,
        )
        results = candidates[: payload.limit]
        reranked = False

    total_ms = (perf_counter() - started) * 1000
    diagnostics = SearchDiagnostics(
        total_ms=round(total_ms, 3),
        lexical_ms=round(lexical_ms, 3),
        embedding_ms=round(embedding_ms, 3),
        vector_ms=round(vector_ms, 3),
        fusion_ms=round(fusion_ms, 3),
        rerank_ms=round(rerank_ms, 3),
        reranked=reranked,
        lexical_candidates=len(lexical),
        vector_candidates=len(vector),
        returned=len(results),
        filters_applied=_filters_applied(filters),
        collection_scope_size=len(collections),
    )
    logger.info(
        "search_completed",
        extra={
            "mode": mode,
            "total_ms": diagnostics.total_ms,
            "lexical_ms": diagnostics.lexical_ms,
            "embedding_ms": diagnostics.embedding_ms,
            "vector_ms": diagnostics.vector_ms,
            "fusion_ms": diagnostics.fusion_ms,
            "rerank_ms": diagnostics.rerank_ms,
            "reranked": diagnostics.reranked,
            "lexical_candidates": diagnostics.lexical_candidates,
            "vector_candidates": diagnostics.vector_candidates,
            "returned": diagnostics.returned,
            "filters_applied": diagnostics.filters_applied,
            "collection_scope_size": diagnostics.collection_scope_size,
        },
    )
    return SearchResponse(
        query=payload.query,
        mode=mode,
        diagnostics=diagnostics,
        results=[
            SearchHit(
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                document_title=item.document_title,
                source_filename=item.source_filename,
                content=item.content,
                score=item.score,
                page_start=item.page_start,
                page_end=item.page_end,
                section=item.section,
            )
            for item in results
        ],
    )
