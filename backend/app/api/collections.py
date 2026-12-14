from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import TenantContext, get_tenant_context
from app.db.session import get_session
from app.schemas.collections import CollectionCreate, CollectionRead
from app.services.collections import CollectionService

router = APIRouter(prefix="/collections", tags=["collections"])
service = CollectionService()
SessionDep = Annotated[AsyncSession, Depends(get_session)]
TenantDep = Annotated[TenantContext, Depends(get_tenant_context)]


@router.post("", response_model=CollectionRead, status_code=status.HTTP_201_CREATED)
async def create_collection(payload: CollectionCreate, session: SessionDep, context: TenantDep):
    try:
        return await service.create(session, tenant_id=context.tenant_id, payload=payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc


@router.get("", response_model=list[CollectionRead])
async def list_collections(session: SessionDep, context: TenantDep):
    return await service.list(session, tenant_id=context.tenant_id)
