from __future__ import annotations

import sys
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "ai-engine"))

from main import app
from cortexx_core import artifact_api
from cortexx_core.job_api import get_session
from cortexx_core.persistence.postgres import Base, make_engine, make_session_factory


@pytest.mark.asyncio
async def test_artifact_upload_extract_download_delete_and_owner_scope(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTEXX_JWT_SECRET", "artifact-test-secret-with-at-least-32-bytes")
    monkeypatch.delenv("CORTEXX_JWT_ISSUER", raising=False)
    monkeypatch.delenv("CORTEXX_JWT_AUDIENCE", raising=False)
    monkeypatch.setattr(artifact_api, "STORAGE_ROOT", tmp_path / "artifact-store")
    monkeypatch.setattr(artifact_api, "MAX_UPLOAD_BYTES", 1024 * 1024)

    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'artifacts.db'}")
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
                "email": "artifact-owner@example.com", "password": "long-enough-password",
            })
            assert first.status_code == 201
            headers = {"Authorization": f"Bearer {first.json()['access_token']}"}
            project = await client.post("/api/projects", headers=headers, json={"name": "Artifact tests"})
            assert project.status_code == 201
            project_id = project.json()["id"]

            uploaded = await client.post(
                "/api/artifacts",
                headers=headers,
                data={"project_id": project_id},
                files={"file": ("report.csv", b"name,score\nalpha,10\nbeta,20\n", "text/csv")},
            )
            assert uploaded.status_code == 201
            metadata = uploaded.json()
            artifact_id = metadata["id"]
            assert metadata["size_bytes"] > 0
            assert len(metadata["sha256"]) == 64

            extracted = await client.get(f"/api/artifacts/{artifact_id}/extract", headers=headers)
            assert extracted.status_code == 200
            assert "alpha" in extracted.json()["text"]
            assert "beta" in extracted.json()["text"]

            downloaded = await client.get(f"/api/artifacts/{artifact_id}/download", headers=headers)
            assert downloaded.status_code == 200
            assert downloaded.content == b"name,score\nalpha,10\nbeta,20\n"

            listing = await client.get("/api/artifacts", headers=headers)
            assert listing.status_code == 200
            assert len(listing.json()) == 1

            second = await client.post("/api/auth/register", json={
                "email": "artifact-other@example.com", "password": "long-enough-password",
            })
            other_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
            hidden = await client.get(f"/api/artifacts/{artifact_id}", headers=other_headers)
            assert hidden.status_code == 404

            deleted = await client.delete(f"/api/artifacts/{artifact_id}", headers=headers)
            assert deleted.status_code == 204
            missing = await client.get(f"/api/artifacts/{artifact_id}", headers=headers)
            assert missing.status_code == 404
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()


@pytest.mark.asyncio
async def test_artifact_rejects_unsupported_extension(tmp_path, monkeypatch):
    monkeypatch.setenv("CORTEXX_JWT_SECRET", "artifact-test-secret-with-at-least-32-bytes")
    monkeypatch.delenv("CORTEXX_JWT_ISSUER", raising=False)
    monkeypatch.delenv("CORTEXX_JWT_AUDIENCE", raising=False)
    monkeypatch.setattr(artifact_api, "STORAGE_ROOT", tmp_path / "artifact-store")
    engine = make_engine(f"sqlite+aiosqlite:///{tmp_path / 'unsupported.db'}")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    factory = make_session_factory(engine)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            user = await client.post("/api/auth/register", json={
                "email": "artifact-type@example.com", "password": "long-enough-password",
            })
            headers = {"Authorization": f"Bearer {user.json()['access_token']}"}
            project = await client.post("/api/projects", headers=headers, json={"name": "Type tests"})
            response = await client.post(
                "/api/artifacts", headers=headers, data={"project_id": project.json()["id"]},
                files={"file": ("payload.exe", b"not executable", "application/octet-stream")},
            )
            assert response.status_code == 415
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()
