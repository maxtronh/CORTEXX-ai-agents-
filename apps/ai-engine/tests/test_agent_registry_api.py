import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cortexx_core.agent_registry import AGENTS
from main import list_agents


def test_agent_registry_is_served_without_legacy_api_dependency():
    payload = asyncio.run(list_agents())

    assert payload["total"] == len(AGENTS)
    assert payload["implemented"] == sum(agent["status"] == "implemented" for agent in AGENTS)
    assert payload["agents"] == AGENTS



def test_shared_registry_matches_canonical_agent_capability_registry():
    repository_root = Path(__file__).resolve().parents[3]
    canonical_path = repository_root / "agents" / "registry" / "agents.json"
    canonical = json.loads(canonical_path.read_text(encoding="utf-8"))
    expected = {
        agent["id"]: agent["status"]
        for agent in canonical["agents"]
    }
    actual = {
        agent["id"]: agent["status"]
        for agent in AGENTS
    }

    assert actual == expected
    assert sum(status == "implemented" for status in actual.values()) == 13
