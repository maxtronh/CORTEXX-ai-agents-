from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import agents, app, health


def test_health_contract():
    assert health()["status"] == "ok"


def test_agent_registry_preserves_twenty_specialists():
    payload = agents()
    assert payload["total"] == 20
    assert len(payload["agents"]) == 20
    assert payload["implemented"] == 13
    assert all(agent["status"] in {"implemented", "planned"} for agent in payload["agents"])


def test_legacy_routes_remain_available():
    paths = {route.path for route in app.routes}
    assert "/api/upload" in paths
    assert "/api/workspaces/{sid}/clean" in paths
    assert "/api/workspaces/{sid}/database" in paths
    assert "/api/workspaces/{sid}/analytics" in paths
    assert "/api/workspaces/{sid}/download/{kind}" in paths
