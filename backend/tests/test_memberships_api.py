import uuid

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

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
