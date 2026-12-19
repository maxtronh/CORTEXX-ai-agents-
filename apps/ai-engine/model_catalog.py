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
        "provider": "ollama",
        "pull_command": "ollama pull qwen3:4b",
    },
    {
        "id": "coding-small",
        "name": "IBM Granite 4.0 Micro",
        "ollama_tag": "granite4:micro",
        "role": "coding",
        "description": "Compact instruction model with code-related tasks, fill-in-the-middle and tool-calling capabilities; benchmark against TIMELORE coding tasks before default routing.",
        "license": "Apache-2.0",
        "license_verified": True,
        "source_url": "https://huggingface.co/ibm-granite/granite-4.0-micro",
        "ollama_url": "https://ollama.com/library/granite4:micro",
        "approx_download_gb": 2.1,
        "recommended_for_16gb_ram": True,
        "provider": "ollama",
        "pull_command": "ollama pull granite4:micro",
    },
    {
        "id": "embeddings",
        "name": "Nomic Embed Text v1.5",
        "ollama_tag": "nomic-embed-text",
        "role": "embeddings",
        "description": "Local text embeddings for document retrieval and semantic search.",
        "license": "Apache-2.0",
        "license_verified": True,
        "source_url": "https://huggingface.co/nomic-ai/nomic-embed-text-v1.5",
        "ollama_url": "https://ollama.com/library/nomic-embed-text",
        "approx_download_gb": 0.3,
        "recommended_for_16gb_ram": True,
        "provider": "ollama",
        "pull_command": "ollama pull nomic-embed-text",
    },
    {
        "id": "ocr",
        "name": "GLM-OCR",
        "ollama_tag": "glm-ocr",
        "role": "document_ocr",
        "description": "Multimodal OCR for document, table and image text extraction. Full document-layout pipeline also uses PP-DocLayoutV3 under Apache-2.0.",
        "license": "MIT",
        "license_verified": True,
        "source_url": "https://huggingface.co/zai-org/GLM-OCR",
        "ollama_url": "https://ollama.com/library/glm-ocr",
        "approx_download_gb": 2.7,
        "recommended_for_16gb_ram": True,
        "provider": "ollama",
        "optional": True,
        "pull_command": "ollama pull glm-ocr",
    },
)


def get_model_catalog() -> list[dict[str, object]]:
    """Return detached records so callers cannot mutate the module registry."""
    return [dict(model) for model in MODEL_CATALOG]
