import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "ai-engine"))

from main import app
from cortexx_core.identity_api import _verify_password
from cortexx_core.job_api import get_session
from cortexx_core.persistence.postgres import Base, make_engine, make_session_factory


@pytest.mark.asyncio
async def test_registration_login_refresh_rotation_and_me(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTEXX_JWT_SECRET", "identity-test-secret-with-at-least-32-bytes")
    monkeypatch.delenv("CORTEXX_JWT_ISSUER", raising=False)
    monkeypatch.delenv("CORTEXX_JWT_AUDIENCE", raising=False)
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'identity.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            body = {"email": "  Person@Example.com ", "password": "long-enough-password", "display_name": "Person"}
            registered = await client.post("/api/auth/register", json=body)
            assert registered.status_code == 201
            data = registered.json()
            assert data["user"]["email"] == "person@example.com"
            assert data["user"]["role"] == "user"
            assert data["refresh_token"]

            duplicate = await client.post("/api/auth/register", json=body)
            assert duplicate.status_code == 409

            headers = {"Authorization": f"Bearer {data['access_token']}"}
            profile = await client.get("/api/auth/me", headers=headers)
            assert profile.status_code == 200
            assert profile.json()["email"] == "person@example.com"

            denied_admin = await client.get("/api/auth/admin/users", headers=headers)
            assert denied_admin.status_code == 403

            wrong_password = await client.post("/api/auth/login", json={"email": "person@example.com", "password": "wrong-password-long"})
            assert wrong_password.status_code == 401

            logged_in = await client.post("/api/auth/login", json={"email": "person@example.com", "password": body["password"]})
            assert logged_in.status_code == 200
            old_refresh = logged_in.json()["refresh_token"]
            rotated = await client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
            assert rotated.status_code == 200
            new_refresh = rotated.json()["refresh_token"]
            assert new_refresh != old_refresh

            replay = await client.post("/api/auth/refresh", json={"refresh_token": old_refresh})
            assert replay.status_code == 401
            revoked = await client.post("/api/auth/refresh", json={"refresh_token": new_refresh})
            assert revoked.status_code == 401

            fresh_login = await client.post("/api/auth/login", json={"email": "person@example.com", "password": body["password"]})
            fresh_token = fresh_login.json()["refresh_token"]
            logout = await client.post("/api/auth/logout", json={"refresh_token": fresh_token})
            assert logout.status_code == 204
            after_logout = await client.post("/api/auth/refresh", json={"refresh_token": fresh_token})
            assert after_logout.status_code == 401
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()


@pytest.mark.asyncio
async def test_password_change_revokes_refresh_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTEXX_JWT_SECRET", "identity-test-secret-with-at-least-32-bytes")
    monkeypatch.delenv("CORTEXX_JWT_ISSUER", raising=False)
    monkeypatch.delenv("CORTEXX_JWT_AUDIENCE", raising=False)
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'password.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            registered = await client.post("/api/auth/register", json={"email": "change@example.com", "password": "original-password"})
            session_data = registered.json()
            headers = {"Authorization": f"Bearer {session_data['access_token']}"}
            changed = await client.post("/api/auth/password", headers=headers, json={
                "current_password": "original-password",
                "new_password": "replacement-password",
            })
            assert changed.status_code == 200
            stale = await client.post("/api/auth/refresh", json={"refresh_token": session_data["refresh_token"]})
            assert stale.status_code == 401
            old_login = await client.post("/api/auth/login", json={"email": "change@example.com", "password": "original-password"})
            assert old_login.status_code == 401
            new_login = await client.post("/api/auth/login", json={"email": "change@example.com", "password": "replacement-password"})
            assert new_login.status_code == 200
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()



@pytest.mark.parametrize(
    "encoded",
    [
        "pbkdf2_sha256$310000$00$00",
        "pbkdf2_sha256$310000$00112233445566778899aabbccddeeff$00",
    ],
)
def test_password_verifier_rejects_malformed_salt_or_digest(encoded):
    assert _verify_password("long-enough-password", encoded) is False
