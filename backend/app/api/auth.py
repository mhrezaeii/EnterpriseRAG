import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.api.dependencies import TenantContext, get_tenant_context
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_session
from app.models.audit import AuditEvent
from app.models.identity import Membership, Tenant, User
from app.schemas.auth import ChangePasswordRequest, LoginRequest, RegisterRequest, RegisterResponse, TokenResponse

router = APIRouter(prefix="/auth", tags=["authentication"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, session: SessionDep):
    user = User(
        email=payload.email.lower(),
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    # Tenant identifiers are internal: generate an opaque, collision-resistant slug.
    tenant = Tenant(name=payload.organization_name, slug=f"org-{uuid.uuid4().hex}")
    try:
        session.add_all([user, tenant])
        await session.flush()
        session.add(Membership(user_id=user.id, tenant_id=tenant.id, role="owner"))
        await session.commit()
        await session.refresh(user)
        return RegisterResponse(user=user)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Email or organization slug is already registered") from exc


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, session: SessionDep):
    # The account's first-created membership is its default workspace. This keeps
    # tenant selection out of the public login contract without guessing from names.
    statement = (
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .join(Tenant, Tenant.id == Membership.tenant_id)
        .where(User.email == payload.email.lower())
        .order_by(Membership.created_at.asc(), Membership.id.asc())
        .limit(1)
    )
    row = (await session.execute(statement)).first()
    if row is None or not verify_password(payload.password, row[0].password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    settings = get_settings()
    token = create_access_token(
        user_id=str(row[0].id),
        tenant_id=str(row[1].tenant_id),
        auth_version=row[0].auth_version,
    )
    return TokenResponse(access_token=token, expires_in=settings.access_token_expire_minutes * 60)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(payload: ChangePasswordRequest, session: SessionDep, context: TenantDep) -> Response:
    user = await session.scalar(select(User).where(User.id == context.user_id).with_for_update())
    if user is None or not verify_password(payload.current_password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must differ from current password",
        )

    user.password_hash = hash_password(payload.new_password)
    user.auth_version += 1
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="user.password_changed",
            resource_type="user",
            resource_id=str(context.user_id),
            details={},
        )
    )
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
