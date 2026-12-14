import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.api.dependencies import (
    TenantContext,
    accessible_collection_ids,
    has_collection_permission,
    require_roles,
)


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


@pytest.mark.asyncio
async def test_admin_collection_scope_is_limited_to_its_tenant() -> None:
    tenant_id = uuid.uuid4()
    collection_id = uuid.uuid4()
    context = TenantContext(tenant_id=tenant_id, user_id=uuid.uuid4(), role="admin")
    result = SimpleNamespace(all=lambda: [collection_id])
    session = SimpleNamespace(scalars=AsyncMock(return_value=result))

    assert await accessible_collection_ids(session, context) == [collection_id]
    statement = session.scalars.await_args.args[0]
    assert "collections.tenant_id" in str(statement)


@pytest.mark.asyncio
async def test_member_collection_scope_comes_from_explicit_grants() -> None:
    tenant_id, user_id, collection_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    context = TenantContext(tenant_id=tenant_id, user_id=user_id, role="member")
    result = SimpleNamespace(all=lambda: [collection_id])
    session = SimpleNamespace(scalars=AsyncMock(return_value=result))

    assert await accessible_collection_ids(session, context) == [collection_id]
    statement = session.scalars.await_args.args[0]
    assert "collection_grants.tenant_id" in str(statement)
    assert "collection_grants.user_id" in str(statement)


@pytest.mark.asyncio
async def test_member_read_permission_accepts_write_grant() -> None:
    tenant_id, user_id, collection_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    context = TenantContext(tenant_id=tenant_id, user_id=user_id, role="member")
    session = SimpleNamespace(scalar=AsyncMock(return_value=uuid.uuid4()))

    assert await has_collection_permission(session, context, collection_id, "read") is True
    statement = session.scalar.await_args.args[0]
    assert "collection_grants.tenant_id" in str(statement)
    assert "collection_grants.user_id" in str(statement)


@pytest.mark.asyncio
async def test_admin_collection_permission_still_checks_tenant_ownership() -> None:
    tenant_id, collection_id = uuid.uuid4(), uuid.uuid4()
    context = TenantContext(tenant_id=tenant_id, user_id=uuid.uuid4(), role="admin")
    session = SimpleNamespace(scalar=AsyncMock(return_value=None))

    assert await has_collection_permission(session, context, collection_id, "write") is False
    statement = session.scalar.await_args.args[0]
    assert "collections.tenant_id" in str(statement)
