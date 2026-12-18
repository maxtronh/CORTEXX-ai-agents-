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



def test_cleaner_preserves_columns_that_normalize_to_the_same_name():
    result = execute_agent_task(AgentTask(
        agent_id="A05",
        records=[
            {"Order ID": 101, "order_id": 202},
            {"Order ID": 102, "order_id": 203},
        ],
    ))
    assert result.output["records"] == [
        {"order_id": 101, "order_id_2": 202},
        {"order_id": 102, "order_id_2": 203},
    ]


def test_agents_reject_excessive_union_of_columns_before_dataframe_creation():
    records = [{f"field_{index}": index} for index in range(251)]
    with pytest.raises(ValueError, match="distinct columns"):
        execute_agent_task(AgentTask(agent_id="A04", records=records))


def test_agent_analytics_converts_non_finite_statistics_to_none():
    result = execute_agent_task(AgentTask(
        agent_id="A13",
        records=[{"value": 1e308}, {"value": 1e308}],
    ))
    assert result.output["numeric_summary"]["value"]["mean"] is None



def test_cleaner_preserves_large_integer_values_when_other_rows_are_null():
    result = execute_agent_task(AgentTask(
        agent_id="A05",
        records=[{"id": 9007199254740993}, {"id": None}],
    ))
    assert result.output["records"][0]["id"] == 9007199254740993
    assert isinstance(result.output["records"][0]["id"], int)
