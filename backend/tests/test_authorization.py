import uuid

import pytest
from fastapi import HTTPException

from app.api.dependencies import TenantContext, require_roles


@pytest.mark.asyncio
async def test_owner_passes_admin_role_gate() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="owner")
    dependency = require_roles("owner", "admin")
    assert await dependency(context) == context


@pytest.mark.asyncio
async def test_admin_passes_admin_role_gate() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="admin")
    dependency = require_roles("owner", "admin")
    assert await dependency(context) == context


@pytest.mark.asyncio
async def test_member_is_rejected_from_admin_role_gate() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="member")
    dependency = require_roles("owner", "admin")
    with pytest.raises(HTTPException) as error:
        await dependency(context)
    assert error.value.status_code == 403
