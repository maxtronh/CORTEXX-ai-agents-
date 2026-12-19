import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from multi_agent_workflows import DEFAULT_AGENT_SEQUENCE, run_multi_agent_workflow


def test_multi_agent_graph_runs_specialists_in_order_and_builds_delivery_outputs():
    result = run_multi_agent_workflow(
        [
            {"order_id": 1, "region": "West", "revenue": 10},
            {"order_id": 1, "region": "West", "revenue": 10},
            {"order_id": 2, "region": "East", "revenue": 20},
        ],
        table_name="orders",
        dialect="postgresql",
        title="Order Intelligence",
    )
    assert result["workflow"] == "multi_agent_data_delivery_v1"
    assert result["status"] == "completed"
    assert result["source_rows"] == 3
    assert result["processed_rows"] == 2
    assert result["agent_sequence"] == list(DEFAULT_AGENT_SEQUENCE)
    assert [step["agent_id"] for step in result["execution_trace"]] == list(DEFAULT_AGENT_SEQUENCE)
    assert all(step["status"] == "completed" for step in result["execution_trace"])
    assert result["agent_outputs"]["A04"]["duplicate_rows"] == 1
    assert result["agent_outputs"]["A13"]["numeric_summary"]["revenue"]["mean"] == 15
    assert result["agent_outputs"]["A12"]["passed"] is True
    assert 'CREATE TABLE "orders"' in result["artifacts"]["sql"]
    assert result["artifacts"]["chart_specification"]["chart_type"] == "bar"
    assert result["artifacts"]["report_markdown"].startswith("# Order Intelligence")


def test_multi_agent_graph_supports_mysql_schema_output():
    result = run_multi_agent_workflow(
        [{"id": 1, "amount": 3.5}],
        dialect="mysql",
        table_name="orders",
    )
    assert "`orders`" in result["artifacts"]["sql"]


@pytest.mark.parametrize("records", [[], [None], ["bad"]])
def test_multi_agent_graph_rejects_invalid_records(records):
    with pytest.raises(ValueError):
        run_multi_agent_workflow(records)


def test_multi_agent_graph_rejects_unsupported_sql_dialect():
    with pytest.raises(ValueError, match="dialect"):
        run_multi_agent_workflow([{"id": 1}], dialect="oracle")
