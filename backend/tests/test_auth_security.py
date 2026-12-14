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
