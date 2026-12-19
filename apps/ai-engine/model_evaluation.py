"""Small, repeatable Ollama model smoke benchmark with transparent checks."""
from __future__ import annotations

import argparse
import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from model_catalog import get_model_catalog

EVALUATION_CASES: tuple[dict[str, Any], ...] = (
    {
        "id": "basic-arithmetic",
        "prompt": "Answer with only the number: what is 19 plus 23?",
        "required_terms": ["42"],
    },
    {
        "id": "python-function",
        "prompt": "Write a Python function named add_numbers that returns the sum of a and b. Output code only.",
        "required_terms": ["def add_numbers", "return"],
    },
    {
        "id": "data-analysis",
        "prompt": "A table has 12 rows and 3 duplicate rows. State the number of unique rows and briefly explain.",
        "required_terms": ["9", "unique"],
    },
)


def score_response(response: str, required_terms: list[str]) -> dict[str, Any]:
    normalized = response.casefold()
    matched = [term for term in required_terms if term.casefold() in normalized]
    return {
        "passed": len(matched) == len(required_terms),
        "matched_terms": matched,
        "required_terms": required_terms,
    }


def _request_json(url: str, payload: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if payload is not None else "GET",
    )
    with urlopen(request, timeout=timeout) as response:
        decoded = json.loads(response.read().decode("utf-8"))
    if not isinstance(decoded, dict):
        raise ValueError("Ollama returned a non-object JSON response")
    return decoded


def evaluate_model(base_url: str, model: str) -> dict[str, Any]:
    cases: list[dict[str, Any]] = []
    for case in EVALUATION_CASES:
        started = time.perf_counter()
        try:
            payload = _request_json(
                f"{base_url.rstrip('/')}/api/chat",
                {
                    "model": model,
                    "stream": False,
                    "messages": [{"role": "user", "content": case["prompt"]}],
                    "options": {"temperature": 0, "num_predict": 256},
                },
                timeout=180,
            )
            message = payload.get("message", {})
            response = message.get("content", "") if isinstance(message, dict) else ""
            check = score_response(response if isinstance(response, str) else "", case["required_terms"])
            cases.append({
                "case_id": case["id"],
                **check,
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "response_chars": len(response) if isinstance(response, str) else 0,
            })
        except (HTTPError, URLError, TimeoutError, ValueError) as exc:
            cases.append({
                "case_id": case["id"],
                "passed": False,
                "error": str(exc)[:300],
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
            })
    passed = sum(case.get("passed") is True for case in cases)
    return {
        "model": model,
        "passed": passed,
        "total": len(cases),
        "pass_rate": round(passed / len(cases), 4) if cases else 0,
        "cases": cases,
    }


def run_evaluation(base_url: str, requested_models: list[str] | None = None) -> dict[str, Any]:
    tags = _request_json(f"{base_url.rstrip('/')}/api/tags")
    installed = tags.get("models", [])
    installed_names = sorted(
        item["name"] for item in installed
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    )
    default_chat_models = [
        str(model["ollama_tag"])
        for model in get_model_catalog()
        if model.get("role") in {"general", "coding"}
    ]
    selected = requested_models if requested_models is not None else default_chat_models
    missing = [name for name in selected if name not in installed_names]
    results = [evaluate_model(base_url, name) for name in selected if name in installed_names]
    return {
        "provider": "ollama",
        "base_url": base_url,
        "installed_models": installed_names,
        "requested_models": selected,
        "not_installed": missing,
        "results": results,
        "note": "Keyword checks are a smoke benchmark, not a substitute for human review or a validated scientific benchmark.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:11434")
    parser.add_argument("--models", default="", help="Comma-separated Ollama model tags; default evaluates all installed models.")
    parser.add_argument("--output", default="model-evaluation-report.json")
    args = parser.parse_args()
    models = [item.strip() for item in args.models.split(",") if item.strip()] or None
    try:
        report = run_evaluation(args.base_url, models)
    except (HTTPError, URLError, TimeoutError, ValueError) as exc:
        parser.error(f"Could not reach Ollama: {exc}")
    with open(args.output, "w", encoding="utf-8") as output:
        json.dump(report, output, indent=2)
        output.write("\n")
    print(json.dumps(report, indent=2))
    return 0 if report["results"] and all(item["pass_rate"] >= 0.66 for item in report["results"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
