import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import TenantContext, get_tenant_context, require_roles
from app.db.session import get_session
from app.models.audit import AuditEvent
from app.models.identity import Membership, Tenant, User
from app.schemas.memberships import MembershipCreate, MembershipRead, MembershipRoleUpdate

router = APIRouter(prefix="/members", tags=["organization members"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]
AdminDep = Annotated[TenantContext, Depends(require_roles("owner", "admin"))]


@router.get("", response_model=list[MembershipRead])
async def list_members(session: SessionDep, context: TenantDep):
    rows = await session.execute(
        select(Membership.user_id, User.email, User.display_name, Membership.role)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == context.tenant_id)
        .order_by(User.email)
    )
    return [
        MembershipRead(user_id=row.user_id, email=row.email, display_name=row.display_name, role=row.role)
        for row in rows
    ]


@router.patch("/{user_id}", response_model=MembershipRead)
async def update_member_role(
    user_id: uuid.UUID,
    payload: MembershipRoleUpdate,
    session: SessionDep,
    context: AdminDep,
):
    # Serialize owner changes so concurrent requests cannot remove the final owner.
    tenant = await session.scalar(select(Tenant).where(Tenant.id == context.tenant_id).with_for_update())
    if tenant is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    membership = await session.scalar(
        select(Membership).where(Membership.tenant_id == context.tenant_id, Membership.user_id == user_id)
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Organization member not found")
    if context.role != "owner" and (membership.role == "owner" or payload.role == "owner"):
        raise HTTPException(status_code=403, detail="Only an owner can change owner privileges")
    if membership.role == "owner" and payload.role != "owner":
        owner_count = await session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.tenant_id == context.tenant_id, Membership.role == "owner")
        )
        if owner_count <= 1:
            raise HTTPException(status_code=409, detail="An organization must retain at least one owner")
    previous_role = membership.role
    membership.role = payload.role
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="membership.role_updated",
            resource_type="membership",
            resource_id=str(user_id),
            details={"previous_role": previous_role, "new_role": payload.role},
        )
    )
    await session.commit()
    user = await session.get(User, user_id)
    return MembershipRead(user_id=user_id, email=user.email, display_name=user.display_name, role=membership.role)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_member(user_id: uuid.UUID, session: SessionDep, context: AdminDep):
    tenant = await session.scalar(select(Tenant).where(Tenant.id == context.tenant_id).with_for_update())
    if tenant is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    membership = await session.scalar(
        select(Membership).where(Membership.tenant_id == context.tenant_id, Membership.user_id == user_id)
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Organization member not found")
    if context.role != "owner" and membership.role == "owner":
        raise HTTPException(status_code=403, detail="Only an owner can remove an owner")
    if membership.role == "owner":
        owner_count = await session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.tenant_id == context.tenant_id, Membership.role == "owner")
        )
        if owner_count <= 1:
            raise HTTPException(status_code=409, detail="An organization must retain at least one owner")
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="membership.removed",
            resource_type="membership",
            resource_id=str(user_id),
            details={"removed_role": membership.role},
        )
    )
    await session.delete(membership)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", response_model=MembershipRead, status_code=status.HTTP_201_CREATED)
async def add_existing_member(payload: MembershipCreate, session: SessionDep, context: AdminDep) -> MembershipRead:
    if context.role != "owner" and payload.role != "member":
        raise HTTPException(status_code=403, detail="Only an owner can grant admin privileges")
    user = await session.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None:
        raise HTTPException(status_code=404, detail="User account not found; the user must register first")
    existing = await session.scalar(
        select(Membership).where(
            Membership.tenant_id == context.tenant_id,
            Membership.user_id == user.id,
        )
    )
    if existing is not None:
        raise HTTPException(status_code=409, detail="User is already an organization member")
    session.add(
        Membership(
            tenant_id=context.tenant_id,
            user_id=user.id,
            role=payload.role,
        )
    )
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="membership.added",
            resource_type="membership",
            resource_id=str(user.id),
            details={"new_role": payload.role},
        )
    )
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="User is already an organization member") from exc
    return MembershipRead(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=payload.role,
    )
