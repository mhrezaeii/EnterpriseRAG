from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_session
from app.models.identity import Membership, Tenant, User
from app.schemas.auth import LoginRequest, RegisterRequest, RegisterResponse, TokenResponse

router = APIRouter(prefix="/auth", tags=["authentication"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]


@router.post("/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, session: SessionDep):
    user = User(
        email=payload.email.lower(),
        display_name=payload.display_name,
        password_hash=hash_password(payload.password),
    )
    tenant = Tenant(name=payload.organization_name, slug=payload.organization_slug)
    try:
        session.add_all([user, tenant])
        await session.flush()
        session.add(Membership(user_id=user.id, tenant_id=tenant.id, role="owner"))
        await session.commit()
        await session.refresh(user)
        return RegisterResponse(user=user, tenant_id=tenant.id, tenant_slug=tenant.slug)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Email or organization slug is already registered") from exc


@router.post("/login", response_model=TokenResponse)
async def login(payload: LoginRequest, session: SessionDep):
    statement = (
        select(User, Membership)
        .join(Membership, Membership.user_id == User.id)
        .where(User.email == payload.email.lower(), Membership.tenant_id == payload.tenant_id)
    )
    row = (await session.execute(statement)).first()
    if row is None or not verify_password(payload.password, row[0].password_hash):
        raise HTTPException(status_code=401, detail="Invalid email, password, or organization")
    settings = get_settings()
    token = create_access_token(user_id=str(row[0].id), tenant_id=str(row[1].tenant_id))
    return TokenResponse(access_token=token, expires_in=settings.access_token_expire_minutes * 60)
