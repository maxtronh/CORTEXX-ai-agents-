import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "ai-engine"))

from main import app
from cortexx_core.job_api import get_session
from cortexx_core.persistence.postgres import Base, make_engine, make_session_factory


@pytest.mark.asyncio
async def test_workbench_sessions_persist_messages_and_enforce_owner_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTEXX_JWT_SECRET", "workbench-test-secret-with-at-least-32-bytes")
    monkeypatch.delenv("CORTEXX_JWT_ISSUER", raising=False)
    monkeypatch.delenv("CORTEXX_JWT_AUDIENCE", raising=False)
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'workbench.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            first = await client.post("/api/auth/register", json={
                "email": "workbench-a@example.com",
                "password": "long-enough-password",
            })
            assert first.status_code == 201
            owner_headers = {"Authorization": f"Bearer {first.json()['access_token']}"}

            created = await client.post("/api/workbench/sessions", headers=owner_headers, json={"title": "New chat"})
            assert created.status_code == 201
            session_id = created.json()["id"]

            blank_message = await client.post(
                f"/api/workbench/sessions/{session_id}/messages",
                headers=owner_headers,
                json={"role": "user", "content": "   "},
            )
            assert blank_message.status_code == 422

            user_message = await client.post(
                f"/api/workbench/sessions/{session_id}/messages",
                headers=owner_headers,
                json={"role": "user", "content": "Build a data quality report"},
            )
            assistant_message = await client.post(
                f"/api/workbench/sessions/{session_id}/messages",
                headers=owner_headers,
                json={"role": "assistant", "content": "I can run the supported data-quality workflow."},
            )
            assert user_message.status_code == 201
            assert assistant_message.status_code == 201

            detail = await client.get(f"/api/workbench/sessions/{session_id}", headers=owner_headers)
            assert detail.status_code == 200
            assert detail.json()["title"] == "Build a data quality report"
            assert [item["role"] for item in detail.json()["messages"]] == ["user", "assistant"]

            sessions = await client.get("/api/workbench/sessions", headers=owner_headers)
            assert sessions.status_code == 200
            assert len(sessions.json()) == 1

            second = await client.post("/api/auth/register", json={
                "email": "workbench-b@example.com",
                "password": "long-enough-password",
            })
            other_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
            forbidden = await client.get(f"/api/workbench/sessions/{session_id}", headers=other_headers)
            assert forbidden.status_code == 404
            other_sessions = await client.get("/api/workbench/sessions", headers=other_headers)
            assert other_sessions.status_code == 200
            assert other_sessions.json() == []
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()
