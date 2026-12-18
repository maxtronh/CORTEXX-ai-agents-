from __future__ import annotations

import os

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError

_bearer = HTTPBearer(auto_error=False)


async def authenticated_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> str:
    secret = os.getenv("CORTEXX_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="JWT authentication is not configured",
        )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Bearer token required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    issuer = os.getenv("CORTEXX_JWT_ISSUER")
    audience = os.getenv("CORTEXX_JWT_AUDIENCE")
    try:
        claims = jwt.decode(
            credentials.credentials,
            secret,
            algorithms=["HS256"],
            issuer=issuer or None,
            audience=audience or None,
            options={
                "require": ["sub", "exp"],
                "verify_iss": bool(issuer),
                "verify_aud": bool(audience),
            },
        )
        subject = claims.get("sub")
        if not isinstance(subject, str) or not subject or len(subject) > 128:
            raise InvalidTokenError("Invalid subject")
        return subject
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
