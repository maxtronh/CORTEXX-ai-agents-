from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from cortexx_core.security_middleware import AuthenticationRateLimitMiddleware


class FakeRedis:
    def __init__(self):
        self.counts = {}

    async def eval(self, script, key_count, key, window):
        count = self.counts.get(key, 0) + 1
        self.counts[key] = count
        return [count, window]


@pytest.mark.asyncio
async def test_login_rate_limit_is_enforced_per_client(monkeypatch):
    monkeypatch.setenv("AUTH_LOGIN_LIMIT", "2")
    app = FastAPI()
    app.state.redis = FakeRedis()
    app.add_middleware(AuthenticationRateLimitMiddleware)

    @app.post("/api/auth/login")
    async def login():
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/auth/login")).status_code == 200
        assert (await client.post("/api/auth/login")).status_code == 200
        limited = await client.post("/api/auth/login")
        assert limited.status_code == 429
        assert limited.headers["retry-after"] == "60"


@pytest.mark.asyncio
async def test_rate_limit_fails_closed_when_redis_is_unavailable():
    app = FastAPI()
    app.state.redis = None
    app.add_middleware(AuthenticationRateLimitMiddleware)

    @app.post("/api/auth/login")
    async def login():
        return {"ok": True}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/api/auth/login")
    assert response.status_code == 503
