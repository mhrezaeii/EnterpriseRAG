import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from fastapi.testclient import TestClient

from app.api.dependencies import TenantContext
from app.api.memberships import add_existing_member
from app.main import app
from app.schemas.memberships import MembershipCreate, MembershipRoleUpdate

client = TestClient(app)


def test_member_management_endpoints_require_authentication() -> None:
    assert client.get("/api/v1/members").status_code == 401
    assert client.post("/api/v1/members", json={"email": "new@example.com"}).status_code == 401
    assert client.patch(f"/api/v1/members/{uuid.uuid4()}", json={"role": "admin"}).status_code == 401
    assert client.delete(f"/api/v1/members/{uuid.uuid4()}").status_code == 401


@pytest.mark.parametrize("role", ["owner", "admin", "member"])
def test_membership_role_update_accepts_supported_roles(role: str) -> None:
    assert MembershipRoleUpdate(role=role).role == role


@pytest.mark.parametrize("role", ["root", "guest", "", None])
def test_membership_role_update_rejects_unknown_roles(role: str) -> None:
    with pytest.raises(ValidationError):
        MembershipRoleUpdate(role=role)



def test_membership_create_accepts_existing_user_roles() -> None:
    assert MembershipCreate(email="member@example.com").role == "member"
    assert MembershipCreate(email="admin@example.com", role="admin").role == "admin"


def test_membership_create_rejects_owner_assignment() -> None:
    with pytest.raises(ValidationError):
        MembershipCreate(email="new-owner@example.com", role="owner")



@pytest.mark.asyncio
async def test_admin_can_add_an_existing_user_as_member() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="admin")
    user = SimpleNamespace(id=uuid.uuid4(), email="member@example.com", display_name="Member")
    session = SimpleNamespace(scalar=AsyncMock(side_effect=[user, None]), add=Mock(), commit=AsyncMock())
    result = await add_existing_member(MembershipCreate(email=user.email), session, context)

    assert result.user_id == user.id
    assert result.role == "member"
    assert result.email == user.email
    session.add.assert_called()
    session.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_admin_cannot_add_an_existing_user_as_admin() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="admin")
    session = SimpleNamespace(scalar=AsyncMock(), add=Mock(), commit=AsyncMock())

    with pytest.raises(HTTPException) as error:
        await add_existing_member(
            MembershipCreate(email="admin@example.com", role="admin"),
            session,
            context,
        )

    assert error.value.status_code == 403
    session.scalar.assert_not_awaited()
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_member_enrollment_rejects_unknown_account() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="owner")
    session = SimpleNamespace(scalar=AsyncMock(return_value=None), add=Mock(), commit=AsyncMock())

    with pytest.raises(HTTPException) as error:
        await add_existing_member(MembershipCreate(email="missing@example.com"), session, context)

    assert error.value.status_code == 404
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_member_enrollment_rejects_existing_membership() -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="owner")
    user = SimpleNamespace(id=uuid.uuid4(), email="member@example.com", display_name="Member")
    session = SimpleNamespace(
        scalar=AsyncMock(side_effect=[user, SimpleNamespace(id=uuid.uuid4())]),
        add=Mock(),
        commit=AsyncMock(),
    )

    with pytest.raises(HTTPException) as error:
        await add_existing_member(MembershipCreate(email=user.email), session, context)

    assert error.value.status_code == 409
    session.commit.assert_not_awaited()
