from typing import Annotated
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import (
    TenantContext,
    accessible_collection_ids,
    get_tenant_context,
    require_roles,
)
from app.db.session import get_session
from app.models.audit import AuditEvent
from app.models.identity import Membership
from app.models.knowledge import Collection, CollectionGrant
from app.schemas.collection_access import CollectionGrantCreate, CollectionGrantRead
from app.schemas.collections import CollectionCreate, CollectionRead
from app.services.collections import CollectionService

router = APIRouter(prefix="/collections", tags=["collections"])
service = CollectionService()
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]
AdminDep = Annotated[TenantContext, Depends(require_roles("owner", "admin"))]


@router.post("", response_model=CollectionRead, status_code=status.HTTP_201_CREATED)
async def create_collection(payload: CollectionCreate, session: SessionDep, context: AdminDep):
    try:
        return await service.create(session, tenant_id=context.tenant_id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("", response_model=list[CollectionRead])
async def list_collections(session: SessionDep, context: TenantDep):
    ids = await accessible_collection_ids(session, context)
    if not ids:
        return []
    result = await session.scalars(
        select(Collection)
        .where(
            Collection.tenant_id == context.tenant_id,
            Collection.id.in_(ids),
        )
        .order_by(Collection.created_at.desc())
    )
    return list(result.all())


@router.get("/{collection_id}/access", response_model=list[CollectionGrantRead])
async def list_collection_access(collection_id: uuid.UUID, session: SessionDep, context: AdminDep):
    collection = await session.scalar(
        select(Collection.id).where(Collection.id == collection_id, Collection.tenant_id == context.tenant_id)
    )
    if collection is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    grants = await session.scalars(
        select(CollectionGrant)
        .where(
            CollectionGrant.tenant_id == context.tenant_id,
            CollectionGrant.collection_id == collection_id,
        )
        .order_by(CollectionGrant.created_at)
    )
    return list(grants.all())


@router.post("/{collection_id}/access", response_model=CollectionGrantRead, status_code=status.HTTP_201_CREATED)
async def grant_collection_access(
    collection_id: uuid.UUID,
    payload: CollectionGrantCreate,
    session: SessionDep,
    context: AdminDep,
):
    collection = await session.scalar(
        select(Collection.id).where(Collection.id == collection_id, Collection.tenant_id == context.tenant_id)
    )
    if collection is None:
        raise HTTPException(status_code=404, detail="Collection not found")
    membership = await session.scalar(
        select(Membership).where(
            Membership.tenant_id == context.tenant_id,
            Membership.user_id == payload.user_id,
        )
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="Organization member not found")
    grant = await session.scalar(
        select(CollectionGrant).where(
            CollectionGrant.tenant_id == context.tenant_id,
            CollectionGrant.collection_id == collection_id,
            CollectionGrant.user_id == payload.user_id,
        )
    )
    if grant is None:
        grant = CollectionGrant(
            tenant_id=context.tenant_id,
            collection_id=collection_id,
            user_id=payload.user_id,
            permission=payload.permission,
        )
        session.add(grant)
    else:
        grant.permission = payload.permission
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="collection.access_granted",
            resource_type="collection_grant",
            resource_id=str(grant.id),
            details={
                "collection_id": str(collection_id),
                "grantee_user_id": str(payload.user_id),
                "permission": payload.permission,
            },
        )
    )
    await session.commit()
    await session.refresh(grant)
    return grant


@router.delete("/{collection_id}/access/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_collection_access(
    collection_id: uuid.UUID,
    user_id: uuid.UUID,
    session: SessionDep,
    context: AdminDep,
):
    grant = await session.scalar(
        select(CollectionGrant).where(
            CollectionGrant.tenant_id == context.tenant_id,
            CollectionGrant.collection_id == collection_id,
            CollectionGrant.user_id == user_id,
        )
    )
    if grant is None:
        raise HTTPException(status_code=404, detail="Collection grant not found")
    session.add(
        AuditEvent(
            tenant_id=context.tenant_id,
            actor_user_id=context.user_id,
            action="collection.access_revoked",
            resource_type="collection_grant",
            resource_id=str(grant.id),
            details={"collection_id": str(collection_id), "grantee_user_id": str(user_id)},
        )
    )
    await session.delete(grant)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
