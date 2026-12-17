import pandas as pd

import app as legacy


def test_legacy_clean_endpoint_uses_extracted_service(tmp_path, monkeypatch):
    sid = "a" * 32
    monkeypatch.setattr(legacy, "WORKDIR", tmp_path)
    monkeypatch.setattr(legacy, "SESSIONS", {sid: {"filename": "sales.csv", "sha256": "abc"}})
    workspace = tmp_path / sid
    workspace.mkdir()
    pd.DataFrame({
        "Sales Amount": [10, 10, None],
        "Region Name": ["west", "west", " "],
    }).to_csv(workspace / "source.csv", index=False)

    result = legacy.clean(sid)

    assert result["before"]["rows"] == 3
    assert result["after"]["rows"] == 2
    assert result["after"]["fields"][0]["name"] == "sales_amount"
    assert result["actions"][0] == "Normalized column names"
    assert (workspace / "cleaned.csv").exists()


def test_legacy_analytics_contract_after_cleaning(tmp_path, monkeypatch):
    sid = "b" * 32
    monkeypatch.setattr(legacy, "WORKDIR", tmp_path)
    monkeypatch.setattr(legacy, "SESSIONS", {sid: {"filename": "sales.csv", "sha256": "def"}})
    workspace = tmp_path / sid
    workspace.mkdir()
    pd.DataFrame({"amount": [10, 20, 30], "region": ["n", "s", "n"]}).to_csv(
        workspace / "source.csv", index=False
    )

    result = legacy.analytics(sid)

    assert result["numeric_summary"]["amount"]["mean"] == 20
    assert result["top_categories"]["region"] == {"n": 2, "s": 1}
