import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agent_runtime import AgentTask, execute_agent_task


def test_profiler_agent_returns_schema_and_missing_counts():
    result = execute_agent_task(AgentTask(
        agent_id="A04",
        records=[{"amount": 10}, {"amount": None}],
    ))
    assert result.status == "completed"
    assert result.output["rows"] == 2
    assert result.output["fields"][0]["missing"] == 1


def test_cleaner_agent_normalizes_columns_and_deduplicates():
    result = execute_agent_task(AgentTask(
        agent_id="A05",
        records=[{"Order Amount": 10}, {"Order Amount": 10}],
    ))
    assert result.output["rows_after"] == 1
    assert result.output["records"] == [{"order_amount": 10}]


def test_analytics_agent_returns_numeric_summary():
    result = execute_agent_task(AgentTask(
        agent_id="A13",
        records=[{"revenue": 10}, {"revenue": 20}],
    ))
    assert result.output["numeric_summary"]["revenue"]["mean"] == 15


def test_quality_agent_detects_duplicate_rows():
    result = execute_agent_task(AgentTask(
        agent_id="A12",
        records=[{"id": 1}, {"id": 1}],
    ))
    assert result.output["passed"] is False
    assert result.output["duplicate_rows"] == 1


def test_unimplemented_agent_is_not_falsely_reported_as_executable():
    with pytest.raises(LookupError, match="no independent execution handler"):
        execute_agent_task(AgentTask(agent_id="A01", records=[{"text": "hello"}]))


def test_agents_reject_nested_json_values():
    with pytest.raises(ValueError, match="nested JSON"):
        execute_agent_task(AgentTask(
            agent_id="A04",
            records=[{"customer": {"id": 1}}],
        ))
