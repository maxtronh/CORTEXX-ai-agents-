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


def test_data_quality_graph_preserves_columns_that_normalize_to_same_name():
    result = run_data_quality_workflow([
        {"Order ID": 101, "order_id": 202},
        {"Order ID": 102, "order_id": 203},
    ])

    assert result["cleaned_records"][0]["order_id"] == 101
    assert result["cleaned_records"][0]["order_id_2"] == 202
    assert result["cleaned_records"][1]["order_id"] == 102
    assert result["cleaned_records"][1]["order_id_2"] == 203
    assert result["quality_gate"]["passed"] is True


def test_large_integer_is_preserved_when_other_rows_have_nulls():
    result = run_data_quality_workflow([
        {"id": 9007199254740993},
        {"id": None},
    ])
    assert result["cleaned_records"][0]["id"] == 9007199254740993
    assert isinstance(result["cleaned_records"][0]["id"], int)


def test_table_budget_rejects_excessive_union_of_columns():
    records = [{f"field_{index}": index} for index in range(251)]
    with pytest.raises(ValueError, match="distinct columns"):
        run_data_quality_workflow(records)


def test_non_finite_statistics_are_returned_as_none():
    result = run_data_quality_workflow([
        {"x": 1e200},
        {"x": -1e200},
    ])
    stats = result["analytics"]["numeric_summary"]["x"]
    assert stats["mean"] == 0.0
    assert stats["std"] is None
    assert all(value is None or abs(value) != float("inf") for value in stats.values())
