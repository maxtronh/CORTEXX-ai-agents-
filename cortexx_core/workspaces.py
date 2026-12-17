from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import HTTPException


def workspace_directory(root: Path, sid: str, sessions: dict[str, dict[str, Any]]) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", sid) or sid not in sessions:
        raise HTTPException(404, "Workspace not found or expired")
    directory = root / sid
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def load_source_dataframe(
    root: Path, sid: str, sessions: dict[str, dict[str, Any]]
) -> pd.DataFrame:
    source_path = workspace_directory(root, sid, sessions) / "source.csv"
    if not source_path.exists():
        raise HTTPException(404, "Source data is unavailable")
    return pd.read_csv(source_path, low_memory=False)


def load_active_dataframe(
    root: Path, sid: str, sessions: dict[str, dict[str, Any]]
) -> pd.DataFrame:
    directory = workspace_directory(root, sid, sessions)
    cleaned_path = directory / "cleaned.csv"
    if cleaned_path.exists():
        return pd.read_csv(cleaned_path, low_memory=False)
    return load_source_dataframe(root, sid, sessions)
