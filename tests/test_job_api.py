import base64
import hashlib
import hmac
import json
import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "ai-engine"))

from main import app
from cortexx_core.job_api import get_session
from cortexx_core.persistence.postgres import Base, make_engine, make_session_factory


class FakeRedis:
    def __init__(self):
        self.messages = []

    async def xadd(self, stream, fields, maxlen=None, approximate=True):
        self.messages.append((stream, fields))
        return f"0-{len(self.messages)}"


def token(subject: str, secret: str) -> str:
    def enc(value):
        return base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).rstrip(b"=").decode()
    header = enc({"alg": "HS256", "typ": "JWT"})
    claims = enc({"sub": subject, "exp": 4102444800})
    signing = f"{header}.{claims}".encode()
    signature = base64.urlsafe_b64encode(hmac.new(secret.encode(), signing, hashlib.sha256).digest()).rstrip(b"=").decode()
    return f"{header}.{claims}.{signature}"


@pytest.mark.asyncio
async def test_durable_job_api_requires_jwt_and_enforces_owner_scope(tmp_path, monkeypatch):
    secret = "test-secret-with-at-least-thirty-two-characters"
    monkeypatch.setenv("CORTEXX_JWT_SECRET", secret)
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'api.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    previous_redis = getattr(app.state, "redis", None)
    previous_factory = getattr(app.state, "session_factory", None)
    fake_redis = FakeRedis()
    app.state.redis = fake_redis
    app.state.session_factory = factory
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            missing = await client.post("/api/projects", json={"name": "private"})
            assert missing.status_code == 401

            owner_headers = {"Authorization": f"Bearer {token('owner-a', secret)}"}
            other_headers = {"Authorization": f"Bearer {token('owner-b', secret)}"}
            project_response = await client.post("/api/projects", headers=owner_headers, json={"name": "durable"})
            assert project_response.status_code == 201
            project_id = project_response.json()["id"]
            listed_projects = await client.get("/api/projects", headers=owner_headers)
            assert listed_projects.status_code == 200
            assert listed_projects.json()[0]["id"] == project_id

            submit_headers = {**owner_headers, "Idempotency-Key": "request-1"}
            body = {"job_type": "data_quality", "payload": {"records": [{"value": 3}]}, "max_attempts": 2}
            first = await client.post(f"/api/projects/{project_id}/jobs", headers=submit_headers, json=body)
            second = await client.post(f"/api/projects/{project_id}/jobs", headers=submit_headers, json=body)
            assert first.status_code == 202
            assert second.status_code == 202
            assert first.json()["id"] == second.json()["id"]
            listed_jobs = await client.get("/api/jobs", headers=owner_headers)
            assert listed_jobs.status_code == 200
            assert any(job["id"] == first.json()["id"] for job in listed_jobs.json())
            assert len(fake_redis.messages) == 2
            assert all(message[1]["job_id"] == first.json()["id"] for message in fake_redis.messages)

            multi_agent = await client.post(
                f"/api/projects/{project_id}/jobs",
                headers={**owner_headers, "Idempotency-Key": "multi-agent-request"},
                json={
                    "job_type": "multi_agent",
                    "payload": {
                        "records": [{"region": "North", "revenue": 42}],
                        "dialect": "postgresql",
                        "table_name": "sales",
                    },
                },
            )
            assert multi_agent.status_code == 202
            assert multi_agent.json()["job_type"] == "multi_agent"
            assert len(fake_redis.messages) == 3
            assert fake_redis.messages[-1][1]["job_type"] == "multi_agent"

            job_id = first.json()["id"]
            forbidden = await client.get(f"/api/jobs/{job_id}", headers=other_headers)
            assert forbidden.status_code == 404
            cancelled = await client.delete(f"/api/jobs/{job_id}", headers=owner_headers)
            assert cancelled.status_code == 200
            assert cancelled.json()["status"] == "cancelled"

            forbidden_events = await client.get(f"/api/jobs/{job_id}/events", headers=other_headers)
            assert forbidden_events.status_code == 404

            streamed = await client.get(f"/api/jobs/{job_id}/events", headers=owner_headers)
            assert streamed.status_code == 200
            assert streamed.headers["content-type"].startswith("text/event-stream")
            assert "event: job.created" in streamed.text
            assert "event: job.cancelled" in streamed.text
            assert "event: job.terminal" in streamed.text

            created_event_id = int(streamed.text.split("id: ", 1)[1].splitlines()[0])
            resumed = await client.get(
                f"/api/jobs/{job_id}/events",
                headers={**owner_headers, "Last-Event-ID": str(created_event_id)},
            )
            assert "event: job.created" not in resumed.text
            assert "event: job.cancelled" in resumed.text
    finally:
        app.dependency_overrides.pop(get_session, None)
        if previous_redis is None:
            del app.state.redis
        else:
            app.state.redis = previous_redis
        if previous_factory is None:
            if hasattr(app.state, "session_factory"):
                del app.state.session_factory
        else:
            app.state.session_factory = previous_factory
        await engine.dispose()
