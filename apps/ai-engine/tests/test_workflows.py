import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from workflows import run_data_quality_workflow


def test_data_quality_graph_runs_all_nodes_and_returns_audit_agents():
    result = run_data_quality_workflow([
        {"Order ID": 1, "Amount": 10},
        {"Order ID": 1, "Amount": 10},
        {"Order ID": 2, "Amount": None},
    ], source_name="orders.json")

    assert result["workflow"] == "data_quality_v1"
    assert result["profile"]["rows"] == 3
    assert len(result["cleaned_records"]) == 2
    assert result["quality_gate"]["passed"] is True
    assert result["invoked_agents"] == ["A04", "A05", "A13", "A12"]
    assert "order_id" in result["cleaned_records"][0]
    assert result["analytics"]["numeric_summary"]["amount"]["count"] == 1


def test_data_quality_graph_rejects_invalid_records():
    with pytest.raises(ValueError, match="at least one row"):
        run_data_quality_workflow([])


def test_data_quality_graph_rejects_nested_json_values():
    with pytest.raises(ValueError, match="must be flattened"):
        run_data_quality_workflow([{"customer": {"id": 1}}])
