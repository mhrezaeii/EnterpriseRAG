from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, get_tenant_context
from app.db.session import get_session
from app.models.conversation import Conversation, ConversationMessage
from app.schemas.conversations import (
    ConversationCreate,
    ConversationDetail,
    ConversationMessageRead,
    ConversationRead,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post("", response_model=ConversationRead, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: ConversationCreate, session: SessionDep, context: TenantDep
) -> ConversationRead:
    conversation = Conversation(
        tenant_id=context.tenant_id,
        user_id=context.user_id,
        title=(payload.title or "New conversation").strip(),
    )
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)
    return ConversationRead.model_validate(conversation)


@router.get("", response_model=list[ConversationRead])
async def list_conversations(
    session: SessionDep,
    context: TenantDep,
    limit: int = Query(default=30, ge=1, le=100),
) -> list[ConversationRead]:
    count_query = (
        select(
            Conversation.id,
            Conversation.title,
            Conversation.created_at,
            Conversation.updated_at,
            func.count(ConversationMessage.id).label("message_count"),
        )
        .outerjoin(
            ConversationMessage,
            (ConversationMessage.tenant_id == Conversation.tenant_id)
            & (ConversationMessage.conversation_id == Conversation.id),
        )
        .where(
            Conversation.tenant_id == context.tenant_id,
            Conversation.user_id == context.user_id,
        )
        .group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(limit)
    )
    rows = (await session.execute(count_query)).all()
    return [
        ConversationRead(
            id=row.id,
            title=row.title,
            created_at=row.created_at,
            updated_at=row.updated_at,
            message_count=row.message_count,
        )
        for row in rows
    ]


@router.get("/{conversation_id}", response_model=ConversationDetail)
async def get_conversation(
    conversation_id: uuid.UUID, session: SessionDep, context: TenantDep
) -> ConversationDetail:
    conversation = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.tenant_id == context.tenant_id,
            Conversation.user_id == context.user_id,
        )
    )
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    messages = await session.scalars(
        select(ConversationMessage)
        .where(
            ConversationMessage.tenant_id == context.tenant_id,
            ConversationMessage.conversation_id == conversation.id,
        )
        .order_by(ConversationMessage.sequence)
    )
    message_items = list(messages.all())
    return ConversationDetail(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        message_count=len(message_items),
        messages=[ConversationMessageRead.model_validate(item) for item in message_items],
    )
