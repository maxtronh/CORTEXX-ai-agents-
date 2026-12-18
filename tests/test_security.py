import base64
import hashlib
import hmac
import json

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


def _resign_payload(token: str, payload: dict) -> str:
    header_part, _, _ = token.split(".")
    payload_part = base64.urlsafe_b64encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    ).rstrip(b"=").decode()
    signing_input = f"{header_part}.{payload_part}"
    signature = hmac.new(SECRET.encode(), signing_input.encode("ascii"), hashlib.sha256).digest()
    signature_part = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    return f"{signing_input}.{signature_part}"


@pytest.mark.parametrize("claim", ["iat", "nbf", "exp"])
def test_access_token_rejects_boolean_time_claims(claim):
    token = create_access_token("user-123", secret=SECRET, now=1_700_000_000)
    header_part, payload_part, _ = token.split(".")
    payload = json.loads(base64.urlsafe_b64decode(payload_part + "=" * (-len(payload_part) % 4)))
    payload[claim] = True
    forged = _resign_payload(token, payload)
    with pytest.raises(InvalidTokenError):
        verify_access_token(forged, secret=SECRET, now=1_700_000_001)


def test_access_token_rejects_noncanonical_signature_encoding():
    token = create_access_token("user-123", secret=SECRET, now=1_700_000_000)
    header, payload, signature = token.split(".")
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    index = alphabet.index(signature[-1])
    alternate = alphabet[(index & ~3) | ((index + 1) & 3)]
    noncanonical = f"{header}.{payload}.{signature[:-1]}{alternate}"
    with pytest.raises(InvalidTokenError):
        verify_access_token(noncanonical, secret=SECRET, now=1_700_000_001)


def test_access_token_converts_json_recursion_error_to_invalid_token():
    header = base64.urlsafe_b64encode(b'{"alg":"HS256","typ":"JWT"}').rstrip(b"=").decode()
    nested_payload = "[" * 2000 + "0" + "]" * 2000
    payload = base64.urlsafe_b64encode(nested_payload.encode()).rstrip(b"=").decode()
    signing_input = f"{header}.{payload}"
    signature = hmac.new(SECRET.encode(), signing_input.encode("ascii"), hashlib.sha256).digest()
    signature_part = base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
    with pytest.raises(InvalidTokenError):
        verify_access_token(f"{signing_input}.{signature_part}", secret=SECRET, now=1_700_000_001)
