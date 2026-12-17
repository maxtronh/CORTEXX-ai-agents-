from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd


def create_sqlite_database(directory: Path, dataframe: pd.DataFrame) -> dict[str, Any]:
    database_path = directory / "workspace.sqlite"
    with sqlite3.connect(database_path) as connection:
        dataframe.to_sql("dataset", connection, if_exists="replace", index=False)
        rows_loaded = connection.execute('SELECT COUNT(*) FROM "dataset"').fetchone()[0]
    return {
        "database": database_path.name,
        "table": "dataset",
        "rows_loaded": int(rows_loaded),
        "engine": "SQLite",
    }
