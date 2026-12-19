from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import time
from datetime import timedelta
from typing import Any
from uuid import uuid4

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from cortexx_core.api_auth import authenticated_claims, authenticated_user
from cortexx_core.persistence.postgres import AuditEvent, RefreshSession, User, utcnow
from cortexx_core.job_api import get_session

router = APIRouter(prefix="/api/auth", tags=["identity"])
_PASSWORD_ITERATIONS = 310_000
_REFRESH_DAYS = 30
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _secret() -> str:
    secret = os.getenv("CORTEXX_JWT_SECRET", "")
    if len(secret.encode("utf-8")) < 32:
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    return secret


def _hash_password(password: str) -> str:
    if not isinstance(password, str) or not 12 <= len(password) <= 1024:
        raise HTTPException(status_code=422, detail="Password must contain 12 to 1024 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PASSWORD_ITERATIONS)
    return "pbkdf2_sha256$%s$%s$%s" % (_PASSWORD_ITERATIONS, salt.hex(), digest.hex())


def _verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256" or not 100_000 <= int(rounds) <= 2_000_000:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        if len(salt) < 16 or len(expected) != 32:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, int(rounds))
        return hmac.compare_digest(actual, expected)
    except (AttributeError, TypeError, ValueError):
        return False


def _new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _audit_identity(
    session,
    *,
    actor_id: str,
    event_type: str,
    resource_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    """Persist security-relevant identity events without credentials or raw PII."""
    session.add(AuditEvent(
        actor_id=actor_id,
        event_type=event_type,
        resource_type="identity",
        resource_id=resource_id,
        details=details or {},
    ))


def _access_token(user: User) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "sub": user.id,
        "role": user.role,
        "iss": os.getenv("CORTEXX_JWT_ISSUER", "cortexx-ai-workforce"),
        "aud": os.getenv("CORTEXX_JWT_AUDIENCE", "cortexx-api"),
        "iat": now,
        "exp": now + 900,
        "jti": secrets.token_urlsafe(16),
    }
    return jwt.encode(claims, _secret(), algorithm="HS256")


def _issue_refresh(user_id: str, token: str) -> RefreshSession:
    return RefreshSession(
        id=str(uuid4()),
        user_id=user_id,
        token_hash=_token_hash(token),
        expires_at=utcnow() + timedelta(days=_REFRESH_DAYS),
    )


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=1024)


class RegisterBody(Credentials):
    display_name: str = Field(default="", max_length=120)


class RefreshBody(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=256)


class LogoutBody(RefreshBody):
    pass


class PasswordChangeBody(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


def _normalize_email(value: str) -> str:
    normalized = value.strip().lower()
    if not _EMAIL_RE.fullmatch(normalized):
        raise HTTPException(status_code=422, detail="A valid email address is required")
    return normalized


def _session_payload(user: User, refresh_token: str) -> dict[str, Any]:
    return {
        "access_token": _access_token(user),
        "token_type": "bearer",
        "expires_in": 900,
        "refresh_token": refresh_token,
        "refresh_expires_in": _REFRESH_DAYS * 86400,
        "user": {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role},
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(body: RegisterBody, session=Depends(get_session)):
    email = _normalize_email(body.email)
    user = User(email=email, display_name=body.display_name.strip(), password_hash=await run_in_threadpool(_hash_password, body.password), role="user")
    refresh_token = _new_refresh_token()
    session.add(user)
    try:
        await session.flush()
        session.add(_issue_refresh(user.id, refresh_token))
        _audit_identity(
            session, actor_id=user.id, event_type="identity.registered",
            resource_id=user.id, details={"role": user.role},
        )
        await session.commit()
        await session.refresh(user)
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists") from exc
    return _session_payload(user, refresh_token)


@router.post("/login")
async def login(body: Credentials, session=Depends(get_session)):
    email = _normalize_email(body.email)
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active or not await run_in_threadpool(_verify_password, body.password, user.password_hash):
        actor_id = user.id if user is not None else "anonymous:" + hmac.new(_secret().encode("utf-8"), email.encode("utf-8"), hashlib.sha256).hexdigest()[:32]
        _audit_identity(
            session, actor_id=actor_id, event_type="identity.login_failed",
            resource_id=user.id if user is not None else None,
            details={"reason": "invalid_credentials"},
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    refresh_token = _new_refresh_token()
    session.add(_issue_refresh(user.id, refresh_token))
    _audit_identity(
        session, actor_id=user.id, event_type="identity.login_succeeded",
        resource_id=user.id,
    )
    await session.commit()
    return _session_payload(user, refresh_token)


@router.post("/refresh")
async def refresh(body: RefreshBody, session=Depends(get_session)):
    now = utcnow()
    result = await session.execute(select(RefreshSession).where(RefreshSession.token_hash == _token_hash(body.refresh_token)))
    old = result.scalar_one_or_none()
    if old is None:
        _audit_identity(
            session, actor_id="anonymous:refresh", event_type="identity.refresh_rejected",
            details={"reason": "unknown_token"},
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if old.revoked_at is not None:
        await session.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == old.user_id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session=False)
        )
        _audit_identity(
            session, actor_id=old.user_id, event_type="identity.refresh_reuse_detected",
            resource_id=old.user_id, details={"reason": "revoked_token_reuse"},
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Refresh-token reuse detected; sessions revoked")
    expires_at = old.expires_at.replace(tzinfo=now.tzinfo) if old.expires_at.tzinfo is None else old.expires_at
    if expires_at <= now:
        _audit_identity(
            session, actor_id=old.user_id, event_type="identity.refresh_rejected",
            resource_id=old.user_id, details={"reason": "expired_token"},
        )
        await session.commit()
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    new_token = _new_refresh_token()
    new_session = _issue_refresh(old.user_id, new_token)
    claim = await session.execute(
        update(RefreshSession)
        .where(RefreshSession.id == old.id, RefreshSession.revoked_at.is_(None), RefreshSession.expires_at > now)
        .values(revoked_at=now, replaced_by_id=new_session.id)
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1:
        await session.rollback()
        raise HTTPException(status_code=401, detail="Refresh token has already been used")
    user_result = await session.execute(select(User).where(User.id == old.user_id, User.is_active.is_(True)))
    user = user_result.scalar_one_or_none()
    if user is None:
        await session.rollback()
        raise HTTPException(status_code=401, detail="Account is unavailable")
    session.add(new_session)
    _audit_identity(
        session, actor_id=user.id, event_type="identity.refresh_rotated",
        resource_id=user.id,
    )
    await session.commit()
    return _session_payload(user, new_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(body: LogoutBody, session=Depends(get_session)):
    result = await session.execute(
        select(RefreshSession.user_id).where(
            RefreshSession.token_hash == _token_hash(body.refresh_token),
            RefreshSession.revoked_at.is_(None),
        )
    )
    user_id = result.scalar_one_or_none()
    await session.execute(
        update(RefreshSession)
        .where(RefreshSession.token_hash == _token_hash(body.refresh_token), RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    if user_id is not None:
        _audit_identity(
            session, actor_id=user_id, event_type="identity.logout",
            resource_id=user_id,
        )
    await session.commit()
    return None


@router.get("/me")
async def me(user_id: str = Depends(authenticated_user), claims: dict[str, Any] = Depends(authenticated_claims), session=Depends(get_session)):
    result = await session.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "role": user.role, "token_role": claims.get("role", "user")}


@router.post("/password")
async def change_password(body: PasswordChangeBody, user_id: str = Depends(authenticated_user), session=Depends(get_session)):
    result = await session.execute(select(User).where(User.id == user_id, User.is_active.is_(True)))
    user = result.scalar_one_or_none()
    if user is None or not await run_in_threadpool(_verify_password, body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    user.password_hash = await run_in_threadpool(_hash_password, body.new_password)
    await session.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
        .execution_options(synchronize_session=False)
    )
    _audit_identity(
        session, actor_id=user_id, event_type="identity.password_changed",
        resource_id=user_id, details={"refresh_sessions_revoked": True},
    )
    await session.commit()
    return {"status": "password_changed", "sessions_revoked": True}


@router.get("/admin/users")
async def list_users(claims: dict[str, Any] = Depends(authenticated_claims), session=Depends(get_session)):
    if claims.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Administrator role required")
    current_admin = await session.execute(
        select(User.role, User.is_active).where(User.id == claims["sub"])
    )
    admin_state = current_admin.one_or_none()
    if admin_state is None or admin_state.role != "admin" or not admin_state.is_active:
        raise HTTPException(status_code=403, detail="Administrator role is no longer active")
    result = await session.execute(select(User.id, User.email, User.display_name, User.role, User.is_active, User.created_at).order_by(User.created_at.desc()).limit(100))
    return {"users": [dict(row._mapping) for row in result.all()]}
