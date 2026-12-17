import sqlite3

import pandas as pd

from cortexx_core.sqlite_store import create_sqlite_database


def test_sqlite_store_creates_dataset_table_and_preserves_rows(tmp_path):
    frame = pd.DataFrame({"item": ["alpha", "beta"], "quantity": [2, 5]})
    result = create_sqlite_database(tmp_path, frame)

    assert result == {
        "database": "workspace.sqlite",
        "table": "dataset",
        "rows_loaded": 2,
        "engine": "SQLite",
    }
    with sqlite3.connect(tmp_path / "workspace.sqlite") as connection:
        rows = connection.execute('SELECT item, quantity FROM "dataset" ORDER BY quantity').fetchall()
    assert rows == [("alpha", 2), ("beta", 5)]
