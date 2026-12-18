"""Security primitives for the CORTEXX authentication layer.

This module intentionally contains no persistence or HTTP routes. User records,
refresh-token rotation, revocation, and route dependencies are separate integration
work and must not be inferred from these primitives alone.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any

_PASSWORD_SCHEME = "pbkdf2_sha256"
_PASSWORD_ITERATIONS = 310_000
_MIN_PASSWORD_LENGTH = 12
_MAX_PASSWORD_LENGTH = 1024
_TOKEN_ALGORITHM = "HS256"


class SecurityConfigurationError(RuntimeError):
    """Raised when required authentication configuration is missing or weak."""


class InvalidTokenError(ValueError):
    """Raised when a token is malformed, invalid, or expired."""


def _b64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64url_decode(value: str) -> bytes:
    if not value or any(ch not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for ch in value):
        raise ValueError("Invalid base64url value")
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 and a fresh random salt."""
    if not isinstance(password, str) or not _MIN_PASSWORD_LENGTH <= len(password) <= _MAX_PASSWORD_LENGTH:
        raise ValueError(f"Password must contain {_MIN_PASSWORD_LENGTH} to {_MAX_PASSWORD_LENGTH} characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS)
    return "$".join((_PASSWORD_SCHEME, str(_PASSWORD_ITERATIONS), _b64url_encode(salt), _b64url_encode(digest)))


def verify_password(password: str, encoded: str) -> bool:
    """Verify a PBKDF2 password hash without leaking comparison timing."""
    try:
        scheme, iterations_text, salt_text, digest_text = encoded.split("$", 3)
        iterations = int(iterations_text)
        if scheme != _PASSWORD_SCHEME or not 100_000 <= iterations <= 2_000_000:
            return False
        salt = _b64url_decode(salt_text)
        expected = _b64url_decode(digest_text)
        if len(salt) < 16 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(actual, expected)
    except (AttributeError, TypeError, ValueError):
        return False


def _jwt_secret(secret: str | bytes | None) -> bytes:
    value = secret if secret is not None else os.getenv("CORTEXX_JWT_SECRET")
    if isinstance(value, str):
        value = value.encode("utf-8")
    if not isinstance(value, bytes) or len(value) < 32:
        raise SecurityConfigurationError("CORTEXX_JWT_SECRET must contain at least 32 bytes")
    return value


def create_access_token(
    subject: str,
    *,
    secret: str | bytes | None = None,
    role: str = "user",
    expires_in: int = 900,
    issuer: str = "cortexx-ai-workforce",
    audience: str = "cortexx-api",
    now: int | None = None,
) -> str:
    """Create a short-lived HS256 access token for a non-empty subject."""
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 128:
        raise ValueError("Token subject must be a non-empty string of at most 128 characters")
    if not isinstance(role, str) or role not in {"user", "admin", "service"}:
        raise ValueError("Unsupported token role")
    if not 1 <= expires_in <= 3600:
        raise ValueError("Access-token lifetime must be between 1 and 3600 seconds")
    issued_at = int(time.time()) if now is None else int(now)
    header = {"alg": _TOKEN_ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "iss": issuer,
        "aud": audience,
        "iat": issued_at,
        "nbf": issued_at,
        "exp": issued_at + expires_in,
        "jti": secrets.token_urlsafe(16),
    }
    signing_input = f"{_b64url_encode(json.dumps(header, separators=(',', ':'), sort_keys=True).encode())}.{_b64url_encode(json.dumps(payload, separators=(',', ':'), sort_keys=True).encode())}"
    signature = hmac.new(_jwt_secret(secret), signing_input.encode("ascii"), hashlib.sha256).digest()
    return f"{signing_input}.{_b64url_encode(signature)}"


def verify_access_token(
    token: str,
    *,
    secret: str | bytes | None = None,
    issuer: str = "cortexx-ai-workforce",
    audience: str = "cortexx-api",
    now: int | None = None,
) -> dict[str, Any]:
    """Validate an HS256 token signature, issuer, audience, and time claims."""
    try:
        if not isinstance(token, str) or len(token) > 8192:
            raise ValueError("Invalid token")
        header_part, payload_part, signature_part = token.split(".")
        header = json.loads(_b64url_decode(header_part))
        payload = json.loads(_b64url_decode(payload_part))
        if not isinstance(header, dict) or header != {"alg": _TOKEN_ALGORITHM, "typ": "JWT"}:
            raise ValueError("Unsupported token header")
        if not isinstance(payload, dict):
            raise ValueError("Invalid token payload")
        signing_input = f"{header_part}.{payload_part}"
        expected = hmac.new(_jwt_secret(secret), signing_input.encode("ascii"), hashlib.sha256).digest()
        supplied = _b64url_decode(signature_part)
        if _b64url_encode(supplied) != signature_part:
            raise ValueError("Non-canonical signature encoding")
        if not hmac.compare_digest(expected, supplied):
            raise ValueError("Invalid signature")
        current = int(time.time()) if now is None else int(now)
        if payload.get("iss") != issuer or payload.get("aud") != audience:
            raise ValueError("Invalid token issuer or audience")
        if not isinstance(payload.get("sub"), str) or not payload["sub"]:
            raise ValueError("Missing token subject")
        if payload.get("role") not in {"user", "admin", "service"}:
            raise ValueError("Invalid token role")
        if not all(type(payload.get(key)) is int for key in ("iat", "nbf", "exp")):
            raise ValueError("Invalid token time claims")
        if payload["iat"] > current + 30 or payload["nbf"] > current or payload["exp"] <= current:
            raise ValueError("Token is not currently valid")
        return payload
    except SecurityConfigurationError:
        raise
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, UnicodeDecodeError, RecursionError) as exc:
        raise InvalidTokenError("Invalid or expired access token") from exc
