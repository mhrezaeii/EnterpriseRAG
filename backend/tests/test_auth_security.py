import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import ValidationError

from app.core.config import DEFAULT_DEVELOPMENT_DATABASE_URL, DEFAULT_DEVELOPMENT_SECRET, Settings
from app.api.dependencies import TenantContext, get_tenant_context
from app.api.auth import change_password, login
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.schemas.auth import ChangePasswordRequest, LoginRequest


def test_login_request_accepts_only_email_and_password() -> None:
    payload = LoginRequest(email="user@example.com", password="long-enough")
    assert payload.email == "user@example.com"
    assert payload.password == "long-enough"


@pytest.mark.parametrize("tenant_field", ["tenant_id", "tenant_slug", "organization_slug"])
def test_login_request_rejects_client_supplied_tenant_identifiers(tenant_field: str) -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        LoginRequest(email="user@example.com", password="long-enough", **{tenant_field: "dazho"})


def test_register_request_rejects_client_supplied_organization_slug() -> None:
    from app.schemas.auth import RegisterRequest

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        RegisterRequest(
            email="user@example.com",
            password="long-enough-password",
            display_name="User",
            organization_name="Example Org",
            organization_slug="example-org",
        )


@pytest.mark.asyncio
async def test_login_resolves_default_workspace_from_first_membership(monkeypatch) -> None:
    tenant_id, user_id = uuid.uuid4(), uuid.uuid4()
    user = SimpleNamespace(id=user_id, password_hash="stored-hash", auth_version=2)
    membership = SimpleNamespace(tenant_id=tenant_id)
    result = SimpleNamespace(first=lambda: (user, membership))
    session = SimpleNamespace(execute=AsyncMock(return_value=result))
    monkeypatch.setattr("app.api.auth.verify_password", Mock(return_value=True))
    monkeypatch.setattr("app.api.auth.create_access_token", Mock(return_value="signed-token"))
    monkeypatch.setattr(
        "app.api.auth.get_settings",
        Mock(return_value=SimpleNamespace(access_token_expire_minutes=30)),
    )

    response = await login(
        LoginRequest(email="user@example.com", password="correct-password"),
        session,
    )

    statement = session.execute.await_args.args[0]
    compiled = str(statement.compile(compile_kwargs={"literal_binds": True}))
    assert "memberships.tenant_id" in compiled
    assert "memberships.created_at" in compiled
    assert "LIMIT" in compiled.upper()
    assert response.access_token == "signed-token"
    assert response.expires_in == 1800


def test_password_hash_verifies_only_original_password() -> None:
    encoded = hash_password("a-long-test-password")
    assert encoded != "a-long-test-password"
    assert verify_password("a-long-test-password", encoded)
    assert not verify_password("another-password", encoded)


def test_access_token_contains_user_and_tenant_claims() -> None:
    token = create_access_token(user_id="user-123", tenant_id="tenant-456")
    claims = decode_access_token(token)
    assert claims["sub"] == "user-123"
    assert claims["tid"] == "tenant-456"
    assert claims["ver"] == 0


def test_access_token_preserves_auth_version() -> None:
    token = create_access_token(user_id="user-123", tenant_id="tenant-456", auth_version=7)
    assert decode_access_token(token)["ver"] == 7


def test_development_settings_keep_local_default_secret() -> None:
    settings = Settings(environment="development")
    assert settings.secret_key == DEFAULT_DEVELOPMENT_SECRET


def test_production_rejects_default_development_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY must be replaced"):
        Settings(environment="production")


def test_production_rejects_short_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(environment="production", secret_key="too-short-secret")


def test_production_rejects_placeholder_secret() -> None:
    with pytest.raises(ValidationError, match="unique random value"):
        Settings(
            environment="production",
            secret_key="replace-with-a-unique-random-secret-at-least-32-characters",
            database_url="postgresql+asyncpg://enterprise_rag:strong-db-password@db:5432/enterprise_rag",
            cors_allowed_origins=["https://app.example.com"],
        )


def test_production_rejects_default_database_credentials() -> None:
    with pytest.raises(ValidationError, match="database credentials"):
        Settings(
            environment="production",
            secret_key="production-secret-material-unique-123",
            database_url=DEFAULT_DEVELOPMENT_DATABASE_URL,
            cors_allowed_origins=["https://app.example.com"],
        )


def test_production_rejects_insecure_cors_origins() -> None:
    with pytest.raises(ValidationError, match="HTTPS origins"):
        Settings(
            environment="production",
            secret_key="production-secret-material-unique-123",
            database_url="postgresql+asyncpg://enterprise_rag:strong-db-password@db:5432/enterprise_rag",
            cors_allowed_origins=["http://localhost:3000"],
        )


def test_production_accepts_unique_secret_and_explicit_secure_origins() -> None:
    settings = Settings(
        environment="production",
        secret_key="production-secret-material-unique-123",
        database_url="postgresql+asyncpg://enterprise_rag:strong-db-password@db:5432/enterprise_rag",
        cors_allowed_origins=["https://app.example.com"],
    )
    assert settings.secret_key == "production-secret-material-unique-123"
    assert settings.cors_allowed_origins == ["https://app.example.com"]


@pytest.mark.asyncio
async def test_tenant_context_rejects_access_token_after_password_change() -> None:
    tenant_id, user_id = uuid.uuid4(), uuid.uuid4()
    token = create_access_token(user_id=str(user_id), tenant_id=str(tenant_id), auth_version=1)
    session = SimpleNamespace(
        scalar=AsyncMock(
            side_effect=[
                SimpleNamespace(role="member"),
                SimpleNamespace(auth_version=2),
            ]
        )
    )
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with pytest.raises(HTTPException) as error:
        await get_tenant_context(credentials, session)

    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_password_change_updates_hash_and_revokes_existing_tokens(monkeypatch) -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="member")
    user = SimpleNamespace(id=context.user_id, password_hash="old-hash", auth_version=3)
    session = SimpleNamespace(scalar=AsyncMock(return_value=user), add=Mock(), commit=AsyncMock())
    monkeypatch.setattr("app.api.auth.verify_password", Mock(side_effect=[True, False]))
    monkeypatch.setattr("app.api.auth.hash_password", Mock(return_value="new-hash"))

    response = await change_password(
        ChangePasswordRequest(current_password="old-password", new_password="new-password-strong"),
        session,
        context,
    )

    assert response.status_code == 204
    assert user.password_hash == "new-hash"
    assert user.auth_version == 4
    session.commit.assert_awaited_once()
    audit_event = session.add.call_args.args[0]
    assert audit_event.action == "user.password_changed"


@pytest.mark.asyncio
async def test_password_change_rejects_incorrect_current_password(monkeypatch) -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="member")
    user = SimpleNamespace(id=context.user_id, password_hash="old-hash", auth_version=0)
    session = SimpleNamespace(scalar=AsyncMock(return_value=user), add=Mock(), commit=AsyncMock())
    monkeypatch.setattr("app.api.auth.verify_password", Mock(return_value=False))

    with pytest.raises(HTTPException) as error:
        await change_password(
            ChangePasswordRequest(current_password="wrong-password", new_password="new-password-strong"),
            session,
            context,
        )

    assert error.value.status_code == 400
    session.commit.assert_not_awaited()


@pytest.mark.asyncio
async def test_password_change_rejects_reusing_current_password(monkeypatch) -> None:
    context = TenantContext(tenant_id=uuid.uuid4(), user_id=uuid.uuid4(), role="member")
    user = SimpleNamespace(id=context.user_id, password_hash="old-hash", auth_version=0)
    session = SimpleNamespace(scalar=AsyncMock(return_value=user), add=Mock(), commit=AsyncMock())
    monkeypatch.setattr("app.api.auth.verify_password", Mock(return_value=True))

    with pytest.raises(HTTPException) as error:
        await change_password(
            ChangePasswordRequest(current_password="same-password", new_password="same-password"),
            session,
            context,
        )

    assert error.value.status_code == 400
    session.commit.assert_not_awaited()


def test_metrics_cannot_be_enabled_without_a_strong_token() -> None:
    with pytest.raises(ValidationError, match="METRICS_TOKEN"):
        Settings(metrics_enabled=True)
