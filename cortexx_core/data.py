from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import HTTPException


SUPPORTED_SUFFIXES = {".csv", ".xlsx", ".xlsm"}


def safe_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", Path(name).name)[:100] or "dataset.csv"


def read_table(raw: bytes, filename: str) -> pd.DataFrame:
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".csv":
            try:
                return pd.read_csv(io.BytesIO(raw), low_memory=False)
            except UnicodeDecodeError:
                return pd.read_csv(io.BytesIO(raw), encoding="latin-1", low_memory=False)
        if suffix in {".xlsx", ".xlsm"}:
            return pd.read_excel(io.BytesIO(raw), engine="openpyxl")
    except Exception as exc:
        raise HTTPException(400, "Could not parse file: " + str(exc)[:200]) from exc
    raise HTTPException(415, "Supported formats: CSV, XLSX, XLSM")


def profile_dataframe(df: pd.DataFrame) -> dict[str, Any]:
    fields = []
    for column in df.columns:
        series = df[column]
        examples = [str(value)[:100] for value in series.dropna().head(3).tolist()]
        fields.append({
            "name": str(column),
            "dtype": str(series.dtype),
            "missing": int(series.isna().sum()),
            "missing_pct": round(float(series.isna().mean() * 100), 2),
            "unique": int(series.nunique(dropna=True)),
            "examples": examples,
        })
    return {
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "duplicate_rows": int(df.duplicated().sum()) if len(df.columns) else 0,
        "memory_bytes": int(df.memory_usage(deep=True).sum()),
        "fields": fields,
    }


def clean_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    cleaned = df.copy()
    cleaned.columns = [
        re.sub(r"\s+", "_", str(column).strip()).lower() or f"column_{index + 1}"
        for index, column in enumerate(cleaned.columns)
    ]
    cleaned = cleaned.loc[:, ~cleaned.columns.duplicated()].drop_duplicates()
    for column in cleaned.select_dtypes(include=["object"]).columns:
        cleaned[column] = cleaned[column].replace(r"^\s*$", pd.NA, regex=True)
    actions = [
        "Normalized column names",
        "Removed duplicate column names (kept first)",
        "Removed exact duplicate rows",
        "Converted blank text to missing values",
        "Did not impute missing values or drop rows for missingness",
    ]
    return cleaned, actions


def descriptive_analytics(df: pd.DataFrame) -> dict[str, Any]:
    numeric: dict[str, Any] = {}
    numeric_columns = list(df.select_dtypes(include="number").columns)
    # An all-null column has no inferable dtype; expose it in the numeric
    # summary with null statistics instead of silently omitting the field.
    all_null_columns = [column for column in df.columns if df[column].isna().all()]
    for column in dict.fromkeys([*numeric_columns, *all_null_columns]):
        series = pd.to_numeric(df[column], errors="coerce").dropna()
        numeric[str(column)] = {
            "count": int(series.count()),
            "mean": None if series.empty else float(series.mean()),
            "median": None if series.empty else float(series.median()),
            "min": None if series.empty else float(series.min()),
            "max": None if series.empty else float(series.max()),
            "std": None if series.count() < 2 else float(series.std()),
        }
    categories: dict[str, Any] = {}
    for column in df.select_dtypes(exclude="number").columns[:12]:
        categories[str(column)] = {
            str(key): int(value)
            for key, value in (
                df[column].astype("string").fillna("<missing>").value_counts().head(10).items()
            )
        }
    return {
        "profile": profile_dataframe(df),
        "numeric_summary": numeric,
        "top_categories": categories,
    }
