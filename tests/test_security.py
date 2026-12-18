import pytest

from cortexx_core.security import (
    InvalidTokenError,
    SecurityConfigurationError,
    create_access_token,
    hash_password,
    verify_access_token,
    verify_password,
)

SECRET = "test-only-secret-with-at-least-32-bytes"


def test_password_hash_is_salted_and_verifiable():
    first = hash_password("correct horse battery staple")
    second = hash_password("correct horse battery staple")
    assert first != second
    assert verify_password("correct horse battery staple", first)
    assert not verify_password("incorrect password", first)


@pytest.mark.parametrize("password", ["short", "", "x" * 1025])
def test_password_policy_rejects_invalid_lengths(password):
    with pytest.raises(ValueError):
        hash_password(password)


def test_password_verifier_rejects_malformed_hash():
    assert not verify_password("anything long enough", "not-a-hash")


def test_access_token_round_trip_and_claims():
    token = create_access_token("user-123", secret=SECRET, role="admin", now=1_700_000_000)
    claims = verify_access_token(token, secret=SECRET, now=1_700_000_001)
    assert claims["sub"] == "user-123"
    assert claims["role"] == "admin"
    assert claims["iss"] == "cortexx-ai-workforce"
    assert claims["aud"] == "cortexx-api"


def test_access_token_rejects_tampering():
    token = create_access_token("user-123", secret=SECRET, now=1_700_000_000)
    parts = token.split(".")
    parts[1] = parts[1][:-1] + ("A" if parts[1][-1] != "A" else "B")
    with pytest.raises(InvalidTokenError):
        verify_access_token(".".join(parts), secret=SECRET, now=1_700_000_001)


def test_access_token_rejects_expired_token():
    token = create_access_token("user-123", secret=SECRET, expires_in=60, now=1_700_000_000)
    with pytest.raises(InvalidTokenError):
        verify_access_token(token, secret=SECRET, now=1_700_000_060)


def test_access_token_requires_strong_secret():
    with pytest.raises(SecurityConfigurationError):
        create_access_token("user-123", secret="too-short")


def test_access_token_rejects_invalid_role():
    with pytest.raises(ValueError):
        create_access_token("user-123", secret=SECRET, role="superuser")
