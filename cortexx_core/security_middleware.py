from __future__ import annotations

import hashlib
import os
from typing import Any

from starlette.responses import JSONResponse


# Atomic fixed-window counter: the first request establishes the expiry.
_INCREMENT_WINDOW = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then redis.call('EXPIRE', KEYS[1], ARGV[1]) end
return {count, redis.call('TTL', KEYS[1])}
"""


class AuthenticationRateLimitMiddleware:
    """Redis-backed, cross-worker limits for credential and refresh endpoints.

    Limits are keyed by the direct TCP peer address. Forwarded headers are
    intentionally ignored because this service does not establish a trusted
    proxy chain itself. Redis errors fail closed for protected endpoints.
    """

    def __init__(self, app: Any) -> None:
        self.app = app
        self.limits = {
            "/api/auth/login": (int(os.getenv("AUTH_LOGIN_LIMIT", "10")), 60),
            "/api/auth/register": (int(os.getenv("AUTH_REGISTER_LIMIT", "5")), 3600),
            "/api/auth/refresh": (int(os.getenv("AUTH_REFRESH_LIMIT", "30")), 60),
        }
        if any(limit < 1 for limit, _ in self.limits.values()):
            raise ValueError("Authentication rate limits must be positive")

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return

        path = scope.get("path", "")
        policy = self.limits.get(path)
        if policy is None:
            await self.app(scope, receive, send)
            return

        limit, window = policy
        peer = scope.get("client")
        address = str(peer[0]) if peer else "unknown"
        # Hash the address so raw client identifiers are not stored in Redis keys.
        fingerprint = hashlib.sha256(address.encode("utf-8")).hexdigest()
        key = f"cortexx:security:rate:{path.rsplit('/', 1)[-1]}:{fingerprint}"

        try:
            redis = scope["app"].state.redis
            count, ttl = await redis.eval(_INCREMENT_WINDOW, 1, key, window)
        except Exception:
            response = JSONResponse(
                {"detail": "Authentication protection temporarily unavailable"},
                status_code=503,
                headers={"Retry-After": "30"},
            )
            await response(scope, receive, send)
            return

        if int(count) > limit:
            response = JSONResponse(
                {"detail": "Too many authentication attempts. Try again later."},
                status_code=429,
                headers={"Retry-After": str(max(1, int(ttl)))},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
