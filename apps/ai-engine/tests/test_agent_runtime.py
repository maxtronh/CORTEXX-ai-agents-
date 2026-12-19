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



def test_cleaner_normalizes_blank_values_before_deduplication():
    result = execute_agent_task(AgentTask(
        agent_id="A05",
        records=[{"value": "   "}, {"value": None}],
    ))
    assert result.output["rows_after"] == 1
    assert result.output["records"] == [{"value": None}]


def test_cleaner_keeps_boolean_and_numeric_values_distinct():
    result = execute_agent_task(AgentTask(
        agent_id="A05",
        records=[{"value": True}, {"value": 1}],
    ))
    assert result.output["rows_after"] == 2
    assert result.output["records"] == [{"value": True}, {"value": 1}]


def test_profile_and_quality_use_type_aware_duplicate_counts():
    records = [{"value": True}, {"value": 1}]
    profile = execute_agent_task(AgentTask(agent_id="A04", records=records))
    quality = execute_agent_task(AgentTask(agent_id="A12", records=records))
    assert profile.output["duplicate_rows"] == 0
    assert quality.output["duplicate_rows"] == 0


def test_analytics_handles_integers_outside_float_range():
    result = execute_agent_task(AgentTask(
        agent_id="A13",
        records=[{"value": 10**309}],
    ))
    summary = result.output["numeric_summary"]["value"]
    assert summary["count"] == 1
    assert summary["mean"] is None
    assert summary["median"] is None
    assert summary["min"] is None
    assert summary["max"] is None


def test_cleaner_can_disable_type_aware_deduplication():
    result = execute_agent_task(AgentTask(
        agent_id="A05",
        records=[{"value": " "}, {"value": None}],
        parameters={"drop_duplicates": False},
    ))
    assert result.output["rows_after"] == 2
    assert result.output["records"] == [{"value": None}, {"value": None}]


def test_schema_designer_generates_safe_sqlite_ddl_without_executing_it():
    result = execute_agent_task(AgentTask(
        agent_id="A06",
        records=[{"Customer Name": "Ada", "total": 12, "active": True}],
        parameters={"table_name": "sales-data", "dialect": "sqlite"},
    ))
    assert result.output["dialect"] == "sqlite"
    assert 'CREATE TABLE "sales_data"' in result.output["sql"]
    assert '"customer_name" TEXT' in result.output["sql"]
    assert '"total" INTEGER' in result.output["sql"]
    assert result.output["execution_performed"] is False


def test_postgres_and_mysql_schema_agents_emit_dialect_specific_ddl():
    records = [{"id": 1, "amount": 12.5, "name": "A"}]
    postgres = execute_agent_task(AgentTask(agent_id="A08", records=records))
    mysql = execute_agent_task(AgentTask(agent_id="A09", records=records))
    assert postgres.output["dialect"] == "postgresql"
    assert '"id" BIGINT' in postgres.output["sql"]
    assert mysql.output["dialect"] == "mysql"
    assert "`id` BIGINT" in mysql.output["sql"]


def test_schema_designer_rejects_unknown_dialect():
    with pytest.raises(ValueError, match="dialect"):
        execute_agent_task(AgentTask(
            agent_id="A06", records=[{"id": 1}], parameters={"dialect": "oracle"},
        ))


def test_visualization_agent_returns_bounded_chart_specification():
    records = [{"month": "Jan", "revenue": 10}, {"month": "Feb", "revenue": 15}]
    result = execute_agent_task(AgentTask(agent_id="A14", records=records))
    assert result.output["chart_type"] == "bar"
    assert result.output["x_key"] == "x"
    assert result.output["series"] == [{"data_key": "revenue", "label": "revenue"}]
    assert len(result.output["data"]) == 2


def test_visualization_requires_numeric_series():
    with pytest.raises(ValueError, match="numeric column"):
        execute_agent_task(AgentTask(agent_id="A14", records=[{"name": "Ada"}]))


def test_bi_report_builder_returns_markdown_and_embedded_metrics():
    result = execute_agent_task(AgentTask(
        agent_id="A15",
        records=[{"region": "West", "revenue": 10}, {"region": "East", "revenue": 20}],
        parameters={"title": "Quarterly Sales"},
    ))
    assert result.output["format"] == "markdown"
    assert result.output["content"].startswith("# Quarterly Sales")
    assert "Rows: 2" in result.output["content"]
    assert result.output["analytics"]["numeric_summary"]["revenue"]["mean"] == 15
