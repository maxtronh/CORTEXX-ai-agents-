import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model_catalog import get_model_catalog
from model_evaluation import EVALUATION_CASES, score_response


def test_catalog_has_local_models_and_no_hosted_provider():
    catalog = get_model_catalog()
    tags = {item["ollama_tag"] for item in catalog}
    assert {"qwen3:4b", "qwen2.5-coder:3b", "nomic-embed-text"} <= tags
    assert all(item["provider"] == "ollama" for item in catalog if "provider" in item) is True


def test_catalog_marks_unverified_license_instead_of_assuming_permission():
    ocr = next(item for item in get_model_catalog() if item["id"] == "ocr")
    assert ocr["license_verified"] is False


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
