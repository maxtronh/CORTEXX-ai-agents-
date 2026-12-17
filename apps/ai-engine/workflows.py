from __future__ import annotations

import re
from typing import Any, TypedDict

import pandas as pd
from langgraph.graph import END, START, StateGraph


class DataQualityState(TypedDict, total=False):
    records: list[dict[str, Any]]
    source_name: str
    dataframe: pd.DataFrame
    profile: dict[str, Any]
    cleaned_records: list[dict[str, Any]]
    analytics: dict[str, Any]
    quality_gate: dict[str, Any]
    invoked_agents: list[str]


def _validate(state: DataQualityState) -> dict[str, Any]:
    records = state.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("records must contain at least one row")
    if any(not isinstance(row, dict) or not row for row in records):
        raise ValueError("each record must be a non-empty JSON object")
    if len(records) > 10_000:
        raise ValueError("maximum 10000 records per synchronous workflow")
    if max(len(row) for row in records) > 250:
        raise ValueError("maximum 250 fields per record")
    if any(isinstance(value, (dict, list)) for row in records for value in row.values()):
        raise ValueError("nested JSON objects and arrays must be flattened before tabular analysis")
    return {"invoked_agents": ["A04"]}


def _profile(state: DataQualityState) -> dict[str, Any]:
    frame = pd.DataFrame(state["records"])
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
        "dataframe": frame,
        "profile": {
            "rows": int(len(frame)),
            "columns": int(len(frame.columns)),
            "duplicate_rows": int(frame.duplicated().sum()) if len(frame.columns) else 0,
            "fields": fields,
        },
    }


def _normalized_unique_columns(columns: list[Any]) -> list[str]:
    """Normalize labels without silently discarding colliding source columns."""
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


def _clean(state: DataQualityState) -> dict[str, Any]:
    frame = state["dataframe"].copy()
    frame.columns = _normalized_unique_columns(list(frame.columns))
    frame = frame.drop_duplicates()
    for column in frame.select_dtypes(include=["object"]).columns:
        frame[column] = frame[column].replace(r"^\\s*$", pd.NA, regex=True)
    records = frame.astype(object).where(pd.notna(frame), None).to_dict(orient="records")
    return {
        "dataframe": frame,
        "cleaned_records": records,
        "invoked_agents": [*state.get("invoked_agents", []), "A05"],
    }


def _analytics(state: DataQualityState) -> dict[str, Any]:
    frame = state["dataframe"]
    numeric: dict[str, Any] = {}
    numeric_columns = list(frame.select_dtypes(include="number").columns)
    all_null_columns = [column for column in frame.columns if frame[column].isna().all()]
    for column in dict.fromkeys([*numeric_columns, *all_null_columns]):
        series = pd.to_numeric(frame[column], errors="coerce").dropna()
        numeric[str(column)] = {
            "count": int(series.count()),
            "mean": None if series.empty else float(series.mean()),
            "median": None if series.empty else float(series.median()),
            "min": None if series.empty else float(series.min()),
            "max": None if series.empty else float(series.max()),
            "std": None if series.count() < 2 else float(series.std()),
        }
    categories: dict[str, Any] = {}
    for column in frame.select_dtypes(exclude="number").columns[:12]:
        categories[str(column)] = {
            str(key): int(value)
            for key, value in frame[column].astype("string").fillna("<missing>").value_counts().head(10).items()
        }
    return {
        "analytics": {"numeric_summary": numeric, "top_categories": categories},
        "invoked_agents": [*state.get("invoked_agents", []), "A13"],
    }


def _quality_gate(state: DataQualityState) -> dict[str, Any]:
    frame = state["dataframe"]
    duplicate_rows = int(frame.duplicated().sum()) if len(frame.columns) else 0
    unique_columns = bool(frame.columns.is_unique)
    return {
        "quality_gate": {
            "passed": duplicate_rows == 0 and unique_columns,
            "duplicate_rows_after_cleaning": duplicate_rows,
            "unique_column_names": unique_columns,
        },
        "invoked_agents": [*state.get("invoked_agents", []), "A12"],
    }


def build_data_quality_graph():
    graph = StateGraph(DataQualityState)
    graph.add_node("validate", _validate)
    graph.add_node("profile", _profile)
    graph.add_node("clean", _clean)
    graph.add_node("analytics", _analytics)
    graph.add_node("quality_gate", _quality_gate)
    graph.add_edge(START, "validate")
    graph.add_edge("validate", "profile")
    graph.add_edge("profile", "clean")
    graph.add_edge("clean", "analytics")
    graph.add_edge("analytics", "quality_gate")
    graph.add_edge("quality_gate", END)
    return graph.compile()


data_quality_graph = build_data_quality_graph()


def run_data_quality_workflow(records: list[dict[str, Any]], source_name: str = "inline.json") -> dict[str, Any]:
    result = data_quality_graph.invoke({"records": records, "source_name": source_name})
    return {
        "workflow": "data_quality_v1",
        "source_name": source_name,
        "profile": result["profile"],
        "cleaned_records": result["cleaned_records"],
        "analytics": result["analytics"],
        "quality_gate": result["quality_gate"],
        "invoked_agents": result["invoked_agents"],
    }
