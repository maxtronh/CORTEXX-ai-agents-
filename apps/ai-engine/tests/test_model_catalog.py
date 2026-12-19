import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model_catalog import get_model_catalog
from model_evaluation import EVALUATION_CASES, score_response


def test_catalog_has_only_local_ollama_models():
    catalog = get_model_catalog()
    assert {item["ollama_tag"] for item in catalog} == {
        "qwen3:4b",
        "granite4:micro",
        "nomic-embed-text",
        "glm-ocr",
    }
    assert all(item["provider"] == "ollama" for item in catalog)


def test_model_licenses_are_explicit_and_verified():
    catalog = get_model_catalog()
    by_id = {item["id"]: item for item in catalog}
    assert by_id["general-small"]["license"] == "Apache-2.0"
    assert by_id["coding-small"]["license"] == "Apache-2.0"
    assert by_id["embeddings"]["license"] == "Apache-2.0"
    assert by_id["ocr"]["license"] == "MIT"
    assert all(item["license_verified"] is True for item in catalog)


def test_catalog_returns_detached_records():
    first = get_model_catalog()
    first[0]["name"] = "changed"
    assert get_model_catalog()[0]["name"] == "Qwen3 4B"


def test_evaluation_score_checks_required_terms_case_insensitively():
    result = score_response("DEF add_numbers(a, b): return a + b", ["def add_numbers", "return"])
    assert result["passed"] is True


def test_evaluation_dataset_has_stable_unique_case_ids():
    ids = [case["id"] for case in EVALUATION_CASES]
    assert len(ids) == len(set(ids))
    assert len(ids) >= 3
