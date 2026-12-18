from __future__ import annotations

import math
import re
import time
import uuid
from typing import Any, Callable

import pandas as pd
from pydantic import BaseModel, Field


class AgentTask(BaseModel):
    agent_id: str = Field(pattern=r"^A\\d{2}$")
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
        base = re.sub(r"\\s+", "_", str(name).strip()).lower() or f"column_{index + 1}"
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


HANDLERS: dict[str, Callable[[list[dict[str, Any]], dict[str, Any]], dict[str, Any]]] = {
    "A04": _profile,
    "A05": _clean,
    "A12": _quality,
    "A13": _analytics,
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
