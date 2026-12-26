from dataclasses import dataclass
from typing import Annotated
import uuid

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_access_token
from app.db.session import get_session
from app.models.identity import Membership, User
from app.models.knowledge import Collection, CollectionGrant

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID
    user_id: uuid.UUID
    role: str


async def get_tenant_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TenantContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required")
    try:
        claims = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(claims["sub"])
        tenant_id = uuid.UUID(claims["tid"])
        token_version = claims.get("ver", 0)
        if isinstance(token_version, bool) or not isinstance(token_version, int) or token_version < 0:
            raise ValueError("Invalid token version")
    except (jwt.InvalidTokenError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token") from exc

    membership = await session.scalar(
        select(Membership).where(
            Membership.user_id == user_id,
            Membership.tenant_id == tenant_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Organization membership is not active")
    user = await session.scalar(select(User).where(User.id == user_id))
    if user is None or user.auth_version != token_version:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token")
    return TenantContext(tenant_id=tenant_id, user_id=user_id, role=membership.role)


def require_roles(*allowed_roles: str):
    async def dependency(context: Annotated[TenantContext, Depends(get_tenant_context)]) -> TenantContext:
        if context.role not in allowed_roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient organization role")
        return context

    return dependency


async def accessible_collection_ids(session: AsyncSession, context: TenantContext) -> list[uuid.UUID]:
    if context.role in {"owner", "admin"}:
        result = await session.scalars(select(Collection.id).where(Collection.tenant_id == context.tenant_id))
        return list(result.all())
    result = await session.scalars(
        select(CollectionGrant.collection_id).where(
            CollectionGrant.tenant_id == context.tenant_id,
            CollectionGrant.user_id == context.user_id,
            CollectionGrant.permission.in_(["read", "write"]),
        )
    )
    return list(result.all())


async def has_collection_permission(
    session: AsyncSession, context: TenantContext, collection_id: uuid.UUID, required: str = "read"
) -> bool:
    if context.role in {"owner", "admin"}:
        return (
            await session.scalar(
                select(Collection.id).where(Collection.id == collection_id, Collection.tenant_id == context.tenant_id)
            )
            is not None
        )
    permissions = {
        "read": ["read", "write"],
        "write": ["write"],
    }
    return (
        await session.scalar(
            select(CollectionGrant.id).where(
                CollectionGrant.tenant_id == context.tenant_id,
                CollectionGrant.collection_id == collection_id,
                CollectionGrant.user_id == context.user_id,
                CollectionGrant.permission.in_(permissions[required]),
            )
        )
        is not None
    )
