from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, get_tenant_context, require_roles
from app.db.session import get_session
from app.models.audit import AuditEvent
from app.schemas.audit import AuditEventRead

router = APIRouter(prefix="/audit-events", tags=["audit events"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
AdminDep = Annotated[TenantContext, Depends(require_roles("owner", "admin"))]


@router.get("", response_model=list[AuditEventRead])
async def list_audit_events(
    session: SessionDep,
    context: AdminDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    result = await session.scalars(
        select(AuditEvent)
        .where(AuditEvent.tenant_id == context.tenant_id)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result.all())
