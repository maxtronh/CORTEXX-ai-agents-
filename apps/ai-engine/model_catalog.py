"""Curated local model catalogue; no hosted inference providers are configured."""
from __future__ import annotations

MODEL_CATALOG: tuple[dict[str, object], ...] = (
    {
        "id": "general-small",
        "name": "Qwen3 4B",
        "ollama_tag": "qwen3:4b",
        "role": "general",
        "description": "General instruction following, multilingual chat and agent planning.",
        "license": "Apache-2.0",
        "license_verified": True,
        "source_url": "https://huggingface.co/Qwen/Qwen3-4B",
        "ollama_url": "https://ollama.com/library/qwen3:4b",
        "approx_download_gb": 2.5,
        "recommended_for_16gb_ram": True,
        "pull_command": "ollama pull qwen3:4b",
    },
    {
        "id": "coder-small",
        "name": "Qwen2.5-Coder 3B",
        "ollama_tag": "qwen2.5-coder:3b",
        "role": "coding",
        "description": "Code generation, explanation, debugging and repository tasks.",
        "license": "Apache-2.0",
        "license_verified": True,
        "source_url": "https://huggingface.co/Qwen/Qwen2.5-Coder-3B-Instruct",
        "ollama_url": "https://ollama.com/library/qwen2.5-coder",
        "approx_download_gb": 1.9,
        "recommended_for_16gb_ram": True,
        "pull_command": "ollama pull qwen2.5-coder:3b",
    },
    {
        "id": "embeddings",
        "name": "Nomic Embed Text",
        "ollama_tag": "nomic-embed-text",
        "role": "embeddings",
        "description": "Local text embeddings for document retrieval and semantic search.",
        "license": "Apache-2.0",
        "license_verified": True,
        "source_url": "https://huggingface.co/nomic-ai/nomic-embed-text-v1.5",
        "ollama_url": "https://ollama.com/library/nomic-embed-text",
        "approx_download_gb": 0.3,
        "recommended_for_16gb_ram": True,
        "pull_command": "ollama pull nomic-embed-text",
    },
    {
        "id": "ocr",
        "name": "GLM-OCR",
        "ollama_tag": "glm-ocr",
        "role": "document_ocr",
        "description": "Image-based document and table text extraction; verify upstream license before commercial use.",
        "license": "Upstream terms require verification",
        "license_verified": False,
        "source_url": "https://huggingface.co/zai-org/GLM-OCR",
        "ollama_url": "https://ollama.com/library/glm-ocr",
        "approx_download_gb": 2.7,
        "recommended_for_16gb_ram": False,
        "pull_command": "ollama pull glm-ocr",
    },
)


def get_model_catalog() -> list[dict[str, object]]:
    """Return detached records so callers cannot mutate the module registry."""
    return [dict(model) for model in MODEL_CATALOG]
