from __future__ import annotations

import os
from typing import Any, Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError

_bearer = HTTPBearer(auto_error=False)


async def authenticated_claims(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict[str, Any]:
    secret = os.getenv("CORTEXX_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="JWT authentication is not configured")
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required", headers={"WWW-Authenticate": "Bearer"})
    issuer = os.getenv("CORTEXX_JWT_ISSUER")
    audience = os.getenv("CORTEXX_JWT_AUDIENCE")
    try:
        claims = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"],
            issuer=issuer,
            audience=audience,
            options={
                "require": ["sub", "exp"],
                "verify_iss": bool(os.getenv("CORTEXX_JWT_ISSUER")),
                "verify_aud": bool(os.getenv("CORTEXX_JWT_AUDIENCE")),
            },
        )
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 128:
            raise InvalidTokenError("Invalid subject")
        if claims.get("role", "user") not in {"user", "admin", "service"}:
            raise InvalidTokenError("Invalid role")
        return claims
    except InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid bearer token", headers={"WWW-Authenticate": "Bearer"}) from exc


async def authenticated_user(claims: dict[str, Any] = Depends(authenticated_claims)) -> str:
    return claims["sub"]


def require_roles(*roles: str) -> Callable:
    allowed = set(roles)
    if not allowed or not allowed.issubset({"user", "admin", "service"}):
        raise ValueError("At least one supported role is required")

    async def role_guard(claims: dict[str, Any] = Depends(authenticated_claims)) -> dict[str, Any]:
        if claims.get("role", "user") not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return claims

    return role_guard
