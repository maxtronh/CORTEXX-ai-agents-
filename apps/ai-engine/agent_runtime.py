from __future__ import annotations

import math
import re
import time
import uuid
from typing import Any, Callable

import pandas as pd
from pydantic import BaseModel, Field


class AgentTask(BaseModel):
    agent_id: str = Field(pattern=r"^A\d{2}$")
    records: list[dict[str, Any]] = Field(min_length=1, max_length=10_000)
    parameters: dict[str, Any] = Field(default_factory=dict)


class AgentResult(BaseModel):
    run_id: str
    agent_id: str
    status: str
    output: dict[str, Any]
    duration_ms: float


MAX_TABLE_COLUMNS = 250
MAX_TABLE_CELLS = 1_000_000


def _normalized_unique_columns(columns: list[Any]) -> list[str]:
    used: set[str] = set()
    normalized: list[str] = []
    for index, name in enumerate(columns):
        base = re.sub(r"\s+", "_", str(name).strip()).lower() or f"column_{index + 1}"
        candidate = base
        suffix = 2
        while candidate in used:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used.add(candidate)
        normalized.append(candidate)
    return normalized


def _frame(records: list[dict[str, Any]]) -> pd.DataFrame:
    if any(not isinstance(row, dict) or not row for row in records):
        raise ValueError("each record must be a non-empty JSON object")
    if max(len(row) for row in records) > MAX_TABLE_COLUMNS:
        raise ValueError("maximum 250 fields per record")
    columns = list(dict.fromkeys(key for row in records for key in row))
    if len(columns) > MAX_TABLE_COLUMNS:
        raise ValueError("maximum 250 distinct columns across the dataset")
    if len(records) * len(columns) > MAX_TABLE_CELLS:
        raise ValueError("dataset exceeds the 1000000-cell processing budget")
    if any(isinstance(value, (dict, list)) for row in records for value in row.values()):
        raise ValueError("nested JSON objects and arrays are not supported by tabular agents")
    return pd.DataFrame({
        column: pd.Series([row.get(column) for row in records], dtype=object)
        for column in columns
    })


def _is_missing(value: Any) -> bool:
    return value is None or value is pd.NA or (
        isinstance(value, float) and math.isnan(value)
    )


def _value_key(value: Any) -> tuple[str, Any]:
    if _is_missing(value):
        return ("null", None)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, (int, float)):
        return ("number", value)
    if isinstance(value, str):
        return ("string", value)
    return (type(value).__name__, repr(value))


def _duplicate_mask(frame: pd.DataFrame) -> list[bool]:
    seen: set[tuple[tuple[str, Any], ...]] = set()
    duplicates: list[bool] = []
    for row in frame.itertuples(index=False, name=None):
        key = tuple(_value_key(value) for value in row)
        duplicates.append(key in seen)
        seen.add(key)
    return duplicates


def _drop_duplicates_typed(frame: pd.DataFrame) -> pd.DataFrame:
    duplicate_mask = _duplicate_mask(frame)
    keep = [index for index, duplicate in enumerate(duplicate_mask) if not duplicate]
    return frame.iloc[keep]


def _normalize_blank_values(frame: pd.DataFrame) -> pd.DataFrame:
    for column in frame.columns:
        values = [
            None if isinstance(value, str) and not value.strip() else value
            for value in frame[column].tolist()
        ]
        frame[column] = pd.Series(values, index=frame.index, dtype=object)
    return frame


def _profile(records: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
    frame = _frame(records)
    fields = []
    for column in frame.columns:
        series = frame[column]
        fields.append({
            "name": str(column),
            "dtype": str(series.dtype),
            "missing": int(series.isna().sum()),
            "unique": int(series.nunique(dropna=True)),
        })
    return {
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
        "duplicate_rows": int(sum(_duplicate_mask(frame))) if len(frame.columns) else 0,
        "fields": fields,
    }


def _clean(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    frame = _normalize_blank_values(_frame(records))
    frame.columns = _normalized_unique_columns(list(frame.columns))
    if parameters.get("drop_duplicates", True):
        frame = _drop_duplicates_typed(frame)
    cleaned = frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")
    return {"records": cleaned, "rows_before": len(records), "rows_after": len(cleaned)}


def _finite_float(value: Any) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _analytics(records: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
    frame = _frame(records)
    numeric: dict[str, Any] = {}
    categorical_columns = []
    for column in frame.columns:
        values = frame[column].dropna().tolist()
        if values and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
            converted = [_finite_float(value) for value in values]
            if any(value is None for value in converted):
                summary = {"count": len(values), "mean": None, "median": None, "min": None, "max": None}
            else:
                series = pd.Series(converted, dtype="float64")
                summary = {
                    "count": int(len(series)),
                    "mean": _finite_float(series.mean()),
                    "median": _finite_float(series.median()),
                    "min": _finite_float(series.min()),
                    "max": _finite_float(series.max()),
                }
            numeric[str(column)] = summary
        else:
            categorical_columns.append(column)
    categories: dict[str, Any] = {}
    for column in categorical_columns[:12]:
        categories[str(column)] = {
            str(key): int(value)
            for key, value in frame[column].astype("string").fillna("<missing>").value_counts().head(10).items()
        }
    return {"numeric_summary": numeric, "top_categories": categories}


def _quality(records: list[dict[str, Any]], _: dict[str, Any]) -> dict[str, Any]:
    frame = _frame(records)
    duplicates = int(sum(_duplicate_mask(frame))) if len(frame.columns) else 0
    unique_columns = bool(frame.columns.is_unique)
    return {
        "passed": duplicates == 0 and unique_columns,
        "duplicate_rows": duplicates,
        "unique_column_names": unique_columns,
        "empty_rows": int(frame.isna().all(axis=1).sum()) if len(frame.columns) else len(records),
    }




def _sql_identifier(value: Any, dialect: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_]", "_", str(value)).strip("_").lower()
    if not name:
        raise ValueError("SQL identifiers must contain at least one alphanumeric character")
    if name[0].isdigit():
        name = f"column_{name}"
    if len(name) > 60:
        name = name[:60]
    quote = "`" if dialect == "mysql" else '"'
    return f"{quote}{name}{quote}"


def _infer_sql_type(values: list[Any], dialect: str) -> str:
    present = [value for value in values if not _is_missing(value)]
    if not present:
        return "TEXT"
    if all(isinstance(value, bool) for value in present):
        return "BOOLEAN" if dialect != "sqlite" else "INTEGER"
    if all(isinstance(value, int) and not isinstance(value, bool) for value in present):
        return "BIGINT" if dialect != "sqlite" else "INTEGER"
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in present):
        return "DOUBLE PRECISION" if dialect == "postgresql" else ("DOUBLE" if dialect == "mysql" else "REAL")
    if all(isinstance(value, str) for value in present):
        return "TEXT" if dialect != "mysql" else "LONGTEXT"
    return "JSONB" if dialect == "postgresql" else ("JSON" if dialect == "mysql" else "TEXT")


def _schema_sql(records: list[dict[str, Any]], parameters: dict[str, Any], dialect: str) -> dict[str, Any]:
    frame = _frame(records)
    table = _sql_identifier(parameters.get("table_name", "generated_data"), dialect)
    source_columns = list(frame.columns)
    normalized = _normalized_unique_columns(source_columns)
    definitions = []
    column_map = []
    for index, (source, target) in enumerate(zip(source_columns, normalized)):
        values = frame[source].tolist()
        sql_type = _infer_sql_type(values, dialect)
        definitions.append(f"  {_sql_identifier(target, dialect)} {sql_type}")
        column_map.append({
            "source_column": str(source),
            "sql_column": target,
            "sql_type": sql_type,
            "nullable": any(_is_missing(value) for value in values),
        })
    statement = f"CREATE TABLE {table} (\\n" + ",\\n".join(definitions) + "\\n);"
    return {
        "dialect": dialect,
        "table_name": table.strip('"`'),
        "sql": statement,
        "columns": column_map,
        "execution_performed": False,
        "warning": "Review inferred types and constraints before running this DDL against a database.",
    }


def _schema_designer(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    dialect = str(parameters.get("dialect", "sqlite")).lower()
    if dialect not in {"sqlite", "postgresql", "mysql"}:
        raise ValueError("dialect must be sqlite, postgresql, or mysql")
    return _schema_sql(records, parameters, dialect)


def _postgres_schema(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    return _schema_sql(records, parameters, "postgresql")


def _mysql_schema(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    return _schema_sql(records, parameters, "mysql")


def _visualization(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    frame = _frame(records)
    numeric = []
    categorical = []
    for column in frame.columns:
        values = [value for value in frame[column].tolist() if not _is_missing(value)]
        if values and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
            numeric.append(str(column))
        else:
            categorical.append(str(column))
    requested = str(parameters.get("chart_type", "auto")).lower()
    if requested not in {"auto", "bar", "line", "scatter"}:
        raise ValueError("chart_type must be auto, bar, line, or scatter")
    chart_type = requested
    if chart_type == "auto":
        chart_type = "bar" if categorical and numeric else ("line" if numeric else "bar")
    x_key = categorical[0] if categorical else str(frame.columns[0])
    series = numeric[:5]
    if not series:
        raise ValueError("visualization requires at least one numeric column")
    data = []
    for _, row in frame.head(500).iterrows():
        item = { "x": str(row.get(x_key)) }
        for column in series:
            value = row.get(column)
            item[column] = _finite_float(value) if not _is_missing(value) else None
        data.append(item)
    return {
        "chart_type": chart_type,
        "x_key": "x",
        "series": [{"data_key": key, "label": key} for key in series],
        "data": data,
        "row_limit": 500,
        "truncated": len(frame) > 500,
        "note": "Chart specification only; no image or dashboard has been rendered.",
    }


def _bi_report(records: list[dict[str, Any]], parameters: dict[str, Any]) -> dict[str, Any]:
    profile = _profile(records, {})
    analytics = _analytics(records, {})
    title = str(parameters.get("title", "Dataset Analysis")).strip()[:120] or "Dataset Analysis"
    lines = [
        f"# {title}",
        "",
        "## Dataset overview",
        f"- Rows: {profile['rows']}",
        f"- Columns: {profile['columns']}",
        f"- Duplicate rows: {profile['duplicate_rows']}",
        "",
        "## Field profile",
    ]
    for field in profile["fields"]:
        lines.append(
            f"- **{field['name']}** — missing: {field['missing']}; unique: {field['unique']}"
        )
    lines.extend(["", "## Numeric summary"])
    for name, stats in analytics["numeric_summary"].items():
        lines.append(
            f"- **{name}** — count: {stats['count']}; mean: {stats['mean']}; "
            f"median: {stats['median']}; min: {stats['min']}; max: {stats['max']}"
        )
    lines.extend(["", "## Category frequencies"])
    for name, counts in analytics["top_categories"].items():
        top = ", ".join(f"{key}: {value}" for key, value in list(counts.items())[:5])
        lines.append(f"- **{name}** — {top or 'No category values'}")
    lines.extend(["", "> Generated from supplied records. Validate business interpretation before decisions."])
    return {
        "title": title,
        "format": "markdown",
        "content": "\\n".join(lines),
        "profile": profile,
        "analytics": analytics,
    }
\n\nHANDLERS: dict[str, Callable[[list[dict[str, Any]], dict[str, Any]], dict[str, Any]]] = {
    "A04": _profile,
    "A05": _clean,
    "A12": _quality,
    "A13": _analytics,\n    "A06": _schema_designer,\n    "A08": _postgres_schema,\n    "A09": _mysql_schema,\n    "A14": _visualization,\n    "A15": _bi_report,
}


def execute_agent_task(task: AgentTask) -> AgentResult:
    handler = HANDLERS.get(task.agent_id)
    if handler is None:
        raise LookupError(f"agent {task.agent_id} has no independent execution handler")
    started = time.perf_counter()
    output = handler(task.records, task.parameters)
    return AgentResult(
        run_id=str(uuid.uuid4()),
        agent_id=task.agent_id,
        status="completed",
        output=output,
        duration_ms=round((time.perf_counter() - started) * 1000, 3),
    )
