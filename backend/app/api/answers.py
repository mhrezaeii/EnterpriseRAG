import logging

from fastapi import APIRouter, Depends, HTTPException
from typing import Annotated
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, get_tenant_context
from app.api.search import search as execute_search
from app.db.session import get_session
from app.schemas.answers import AnswerCitation, AnswerRequest, AnswerResponse
from app.services.answering import SYSTEM_PROMPT, build_user_prompt, parse_grounded_output
from app.services.evidence import assemble_evidence
from app.services.generation_factory import get_generation_provider

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/answers", tags=["answers"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post("", response_model=AnswerResponse)
async def answer(payload: AnswerRequest, session: SessionDep, context: TenantDep) -> AnswerResponse:
    retrieval = await execute_search(payload, session, context)
    evidence = assemble_evidence(retrieval.results)
    if not evidence:
        return AnswerResponse(
            query=payload.query,
            answer="",
            abstained=True,
            reason="no_retrieved_evidence",
            citations=[],
            retrieval_diagnostics=retrieval.diagnostics,
        )

    history: list[dict[str, str]] = []
    if payload.conversation_id is not None:
        conversation = await session.scalar(
            select(Conversation).where(
                Conversation.id == payload.conversation_id,
                Conversation.tenant_id == context.tenant_id,
                Conversation.user_id == context.user_id,
            )
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
        previous_messages = await session.scalars(
            select(ConversationMessage)
            .where(
                ConversationMessage.tenant_id == context.tenant_id,
                ConversationMessage.conversation_id == conversation.id,
            )
            .order_by(ConversationMessage.sequence.desc())
            .limit(10)
        )
        history = [{"role": item.role, "content": item.content} for item in reversed(list(previous_messages.all()))]

    try:
        provider = get_generation_provider()
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Generation provider configuration is incomplete") from exc
    if provider is None:
        raise HTTPException(status_code=503, detail="Generation provider is not configured")

    try:
        output = await provider.generate(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=build_user_prompt(payload.query, evidence, history),
        )
        grounded = parse_grounded_output(output, evidence)
    except Exception as exc:
        logger.warning("grounded_generation_failed", extra={"model": provider.model_name}, exc_info=True)
        raise HTTPException(status_code=503, detail="Generation provider is unavailable") from exc

    evidence_by_id = {item.source_id: item for item in evidence}
    citations = [
        AnswerCitation(
            source_id=source_id,
            chunk_id=evidence_by_id[source_id].chunk_id,
            document_id=evidence_by_id[source_id].document_id,
            document_title=evidence_by_id[source_id].document_title,
            source_filename=evidence_by_id[source_id].source_filename,
            page_start=evidence_by_id[source_id].page_start,
            page_end=evidence_by_id[source_id].page_end,
            section=evidence_by_id[source_id].section,
        )
        for source_id in grounded.citations
    ]
    logger.info(
        "grounded_answer_completed",
        extra={
            "model": provider.model_name,
            "abstained": grounded.abstained,
            "citation_count": len(citations),
            "evidence_count": len(evidence),
        },
    )
    return AnswerResponse(
        query=payload.query,
        answer=grounded.answer,
        abstained=grounded.abstained,
        reason=grounded.reason,
        citations=citations,
        retrieval_diagnostics=retrieval.diagnostics,
    )
