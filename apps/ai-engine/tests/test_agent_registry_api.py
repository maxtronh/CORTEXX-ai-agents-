import asyncio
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
