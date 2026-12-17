import pandas as pd

from cortexx_core.data import clean_dataframe, descriptive_analytics, profile_dataframe, safe_filename


def test_safe_filename_strips_path_and_unsafe_characters():
    assert safe_filename("../../sales data?.csv") == "sales_data_.csv"


def test_profile_reports_missing_and_duplicates():
    frame = pd.DataFrame({"amount": [10, None, 10], "region": ["west", "east", "west"]})
    result = profile_dataframe(frame)
    assert result["rows"] == 3
    assert result["columns"] == 2
    assert result["duplicate_rows"] == 1
    assert result["fields"][0]["missing"] == 1


def test_cleaning_is_deterministic_and_does_not_impute():
    frame = pd.DataFrame({"Sales Amount": [10, 10, None], "Region": ["west", "west", " "]})
    cleaned, actions = clean_dataframe(frame)
    assert list(cleaned.columns) == ["sales_amount", "region"]
    assert len(cleaned) == 2
    assert pd.isna(cleaned.iloc[1]["sales_amount"])
    assert len(actions) == 5


def test_analytics_handles_empty_numeric_values():
    frame = pd.DataFrame({"amount": [None, None], "kind": ["a", "b"]})
    result = descriptive_analytics(frame)
    assert result["numeric_summary"]["amount"]["mean"] is None
    assert result["top_categories"]["kind"] == {"a": 1, "b": 1}
