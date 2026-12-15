import pytest
from pydantic import ValidationError

from app.core.config import DEFAULT_DEVELOPMENT_SECRET, Settings
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password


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


def test_development_settings_keep_local_default_secret() -> None:
    settings = Settings(environment="development")
    assert settings.secret_key == DEFAULT_DEVELOPMENT_SECRET


def test_production_rejects_default_development_secret() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY must be replaced"):
        Settings(environment="production")


def test_production_rejects_short_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(environment="production", secret_key="too-short-secret")


def test_production_accepts_unique_strong_secret() -> None:
    settings = Settings(environment="production", secret_key="production-secret-material-unique-123")
    assert settings.secret_key == "production-secret-material-unique-123"
