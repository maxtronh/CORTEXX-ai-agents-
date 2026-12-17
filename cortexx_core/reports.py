from __future__ import annotations

import io
import json
import time
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd

from .data import descriptive_analytics, profile_dataframe


def build_quality_bundle(
    directory: Path,
    sid: str,
    session: dict[str, Any],
    dataframe: pd.DataFrame,
) -> io.BytesIO:
    source_path = directory / "source.csv"
    cleaned_path = directory / "cleaned.csv"
    database_path = directory / "workspace.sqlite"
    report = {
        "workspace_id": sid,
        "source": session["filename"],
        "source_sha256": session["sha256"],
        "generated_at_unix": int(time.time()),
        "profile": profile_dataframe(dataframe),
        "analytics": descriptive_analytics(dataframe),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(source_path, "source_normalized.csv")
        if cleaned_path.exists():
            archive.write(cleaned_path, "cleaned_dataset.csv")
        if database_path.exists():
            archive.write(database_path, "workspace.sqlite")
        archive.writestr("quality_analytics_report.json", json.dumps(report, indent=2, default=str))
        archive.writestr(
            "README.txt",
            "CORTEXX export bundle. Data is temporary; retain this ZIP locally.\\n",
        )
    buffer.seek(0)
    return buffer
