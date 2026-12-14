from dataclasses import dataclass
from typing import Annotated
import uuid

from fastapi import Header, HTTPException, status
from app.core.config import get_settings

@dataclass(frozen=True)
class TenantContext:
    tenant_id: uuid.UUID
    user_id: uuid.UUID

async def get_tenant_context(
    x_tenant_id: Annotated[str | None, Header()] = None,
    x_user_id: Annotated[str | None, Header()] = None,
) -> TenantContext:
    """Development-only identity stub; never trust client-supplied tenant headers in production."""
    if get_settings().environment != "development":
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Authentication provider is not configured")
    if not x_tenant_id or not x_user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        return TenantContext(tenant_id=uuid.UUID(x_tenant_id), user_id=uuid.UUID(x_user_id))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid identity context") from exc