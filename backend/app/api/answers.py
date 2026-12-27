import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, get_tenant_context
from app.api.search import search as execute_search
from app.db.session import get_session
from app.models.conversation import Conversation, ConversationMessage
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
    # Lock an existing conversation before reading its history or appending a turn.
    conversation = None
    if payload.conversation_id is not None:
        conversation = await session.scalar(
            select(Conversation)
            .where(
                Conversation.id == payload.conversation_id,
                Conversation.tenant_id == context.tenant_id,
                Conversation.user_id == context.user_id,
            )
            .with_for_update()
        )
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = Conversation(
            tenant_id=context.tenant_id,
            user_id=context.user_id,
            title=payload.query.strip()[:200] or "New conversation",
        )
        session.add(conversation)
        await session.flush()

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

    retrieval = await execute_search(payload, session, context)
    evidence = assemble_evidence(retrieval.results)
    if not evidence:
        grounded_answer = "No relevant evidence was found in the selected documents. Check that document ingestion completed successfully and that the selected collection contains searchable content."
        grounded_citations: tuple[str, ...] = ()
        abstained = True
        reason = "no_retrieved_evidence"
    else:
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

        grounded_answer = grounded.answer
        grounded_citations = grounded.citations
        abstained = grounded.abstained
        reason = grounded.reason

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
        for source_id in grounded_citations
    ]

    next_sequence = await session.scalar(
        select(func.coalesce(func.max(ConversationMessage.sequence), 0)).where(
            ConversationMessage.tenant_id == context.tenant_id,
            ConversationMessage.conversation_id == conversation.id,
        )
    )
    diagnostics_snapshot = retrieval.diagnostics.model_dump(mode="json")
    citation_snapshot = [item.model_dump(mode="json") for item in citations]
    session.add_all(
        [
            ConversationMessage(
                tenant_id=context.tenant_id,
                conversation_id=conversation.id,
                sequence=next_sequence + 1,
                role="user",
                content=payload.query,
            ),
            ConversationMessage(
                tenant_id=context.tenant_id,
                conversation_id=conversation.id,
                sequence=next_sequence + 2,
                role="assistant",
                content=grounded_answer,
                citations=citation_snapshot,
                diagnostics=diagnostics_snapshot,
            ),
        ]
    )
    conversation.updated_at = func.now()
    await session.commit()

    logger.info(
        "grounded_answer_completed",
        extra={
            "abstained": abstained,
            "citation_count": len(citations),
            "evidence_count": len(evidence),
            "conversation_id": str(conversation.id),
        },
    )
    return AnswerResponse(
        query=payload.query,
        answer=grounded_answer,
        abstained=abstained,
        reason=reason,
        citations=citations,
        retrieval_diagnostics=retrieval.diagnostics,
        conversation_id=conversation.id,
    )
