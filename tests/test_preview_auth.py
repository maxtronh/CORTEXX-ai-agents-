import base64

from fastapi.testclient import TestClient

from app import app


def test_preview_health_is_public(monkeypatch):
    monkeypatch.delenv("PREVIEW_USERNAME", raising=False)
    monkeypatch.delenv("PREVIEW_PASSWORD", raising=False)
    response = TestClient(app).get("/health")
    assert response.status_code == 200


def test_preview_requires_authentication(monkeypatch):
    monkeypatch.setenv("PREVIEW_USERNAME", "preview")
    monkeypatch.setenv("PREVIEW_PASSWORD", "test-secret")
    response = TestClient(app).get("/")
    assert response.status_code == 401
    assert response.headers["www-authenticate"].startswith("Basic")


def test_preview_accepts_valid_basic_credentials(monkeypatch):
    monkeypatch.setenv("PREVIEW_USERNAME", "preview")
    monkeypatch.setenv("PREVIEW_PASSWORD", "test-secret")
    token = base64.b64encode(b"preview:test-secret").decode("ascii")
    response = TestClient(app).get("/", headers={"Authorization": f"Basic {token}"})
    assert response.status_code == 200
    assert "TIMELORE AI SYSTEM" in response.text
