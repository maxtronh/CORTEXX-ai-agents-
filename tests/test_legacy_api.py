from pathlib import Path
import sys

# Ensure the repository root is importable when pytest is invoked via its console script.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient

from app import app

client = TestClient(app)


def test_health_contract():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_agent_registry_preserves_twenty_specialists():
    response = client.get("/api/agents")
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 20
    assert len(payload["agents"]) == 20
    assert payload["implemented"] == 9
    assert all(agent["status"] in {"implemented", "planned"} for agent in payload["agents"])
