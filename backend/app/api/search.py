from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, accessible_collection_ids, get_tenant_context
from app.db.session import get_session
from app.models.knowledge import Collection
from app.schemas.search import SearchHit, SearchRequest, SearchResponse
from app.services.embedding_factory import get_embedding_provider
from app.services.embeddings import validate_embedding
from app.services.retrieval import lexical_search, reciprocal_rank_fusion, vector_search

router = APIRouter(prefix="/search", tags=["search"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post("", response_model=SearchResponse)
async def search(payload: SearchRequest, session: SessionDep, context: TenantDep) -> SearchResponse:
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

    lexical = await lexical_search(
        session,
        tenant_id=context.tenant_id,
        collection_ids=collections,
        query=payload.query,
        limit=payload.limit * 3,
    )
    provider = get_embedding_provider()
    if provider is None:
        results = lexical[: payload.limit]
        mode = "lexical"
    else:
        try:
            query_embedding = await provider.embed_query(payload.query)
            validate_embedding(query_embedding, provider.dimensions)
            vector = await vector_search(
                session,
                tenant_id=context.tenant_id,
                collection_ids=collections,
                query_vector=query_embedding.vector,
                limit=payload.limit * 3,
            )
            results = reciprocal_rank_fusion(vector, lexical, limit=payload.limit)
            mode = "hybrid"
        except Exception as exc:
            raise HTTPException(
                status_code=503, detail="Embedding provider is unavailable or returned invalid data"
            ) from exc

    return SearchResponse(
        query=payload.query,
        mode=mode,
        results=[
            SearchHit(
                chunk_id=item.chunk_id,
                document_id=item.document_id,
                content=item.content,
                score=item.score,
                page_start=item.page_start,
                page_end=item.page_end,
                section=item.section,
            )
            for item in results
        ],
    )
