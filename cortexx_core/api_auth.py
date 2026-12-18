from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer = HTTPBearer(auto_error=False)


def _decode_segment(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


async def require_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = None,
) -> str:
    # The endpoint dependency supplies credentials explicitly via HTTPBearer below.
    raise RuntimeError("Use authenticated_user dependency")


async def authenticated_user(
    credentials: HTTPAuthorizationCredentials | None = __import__("fastapi").Depends(_bearer),
) -> str:
    secret = os.getenv("CORTEXX_JWT_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT authentication is not configured",
        )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    try:
        parts = credentials.credentials.split(".")
        if len(parts) != 3:
            raise ValueError("Malformed JWT")
        header = json.loads(_decode_segment(parts[0]))
        claims: dict[str, Any] = json.loads(_decode_segment(parts[1]))
        if header.get("alg") != "HS256" or header.get("typ", "JWT") != "JWT":
            raise ValueError("Unsupported JWT algorithm")
        signing_input = f"{parts[0]}.{parts[1]}".encode()
        expected = hmac.new(secret.encode(), signing_input, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _decode_segment(parts[2])):
            raise ValueError("Invalid signature")
        if not isinstance(claims.get("sub"), str) or not claims["sub"] or len(claims["sub"]) > 128:
            raise ValueError("Invalid subject")
        if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] <= time.time():
            raise ValueError("Expired token")
        issuer = os.getenv("CORTEXX_JWT_ISSUER")
        audience = os.getenv("CORTEXX_JWT_AUDIENCE")
        if issuer and claims.get("iss") != issuer:
            raise ValueError("Invalid issuer")
        if audience:
            aud = claims.get("aud")
            if audience not in (aud if isinstance(aud, list) else [aud]):
                raise ValueError("Invalid audience")
        return claims["sub"]
    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=401, detail="Invalid bearer token", headers={"WWW-Authenticate": "Bearer"}) from exc
