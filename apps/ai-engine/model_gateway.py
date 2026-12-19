from __future__ import annotations

import base64
import binascii
import json
import os
import re
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator

from cortexx_core.api_auth import authenticated_user
from model_catalog import get_model_catalog

router = APIRouter(prefix="/api/models", tags=["models"])
_MODEL_NAME = re.compile(r"^[A-Za-z0-9._:/-]{1,120}$")
_MAX_IMAGE_BYTES = 8 * 1024 * 1024


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1, max_length=8000)
    images: list[str] = Field(default_factory=list, max_length=4)

    @field_validator("images")
    @classmethod
    def validate_base64_images(cls, images: list[str]) -> list[str]:
        for image in images:
            if len(image) > ((_MAX_IMAGE_BYTES + 2) // 3) * 4:
                raise ValueError("image exceeds the 8 MiB limit")
            try:
                decoded = base64.b64decode(image, validate=True)
            except (binascii.Error, ValueError) as exc:
                raise ValueError("images must be base64-encoded bytes") from exc
            if not decoded or len(decoded) > _MAX_IMAGE_BYTES:
                raise ValueError("image must be non-empty and no larger than 8 MiB")
        return images

    @model_validator(mode="after")
    def images_require_user_message(self):
        if self.images and self.role != "user":
            raise ValueError("images are only accepted on user messages")
        return self


class ChatRequest(BaseModel):
    model: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9._:/-]{1,120}$")
    role: Literal["general", "coding", "document_ocr"] = "general"
    messages: list[ChatMessage] = Field(min_length=1, max_length=32)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    num_predict: int = Field(default=1024, ge=1, le=2048)

    @field_validator("model")
    @classmethod
    def reject_parent_path_segments(cls, value: str | None) -> str | None:
        if value is not None and any(segment == ".." for segment in value.split("/")):
            raise ValueError("model identifier contains an invalid path segment")
        return value

    @model_validator(mode="after")
    def validate_ocr_role(self):
        has_images = any(message.images for message in self.messages)
        if self.role == "document_ocr" and not has_images:
            raise ValueError("document_ocr role requires at least one user image")
        if has_images and self.role != "document_ocr":
            raise ValueError("image inputs require the document_ocr role")
        return self


class EmbeddingRequest(BaseModel):
    model: str | None = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9._:/-]{1,120}$")
    input: list[str] = Field(min_length=1, max_length=32)

    @field_validator("input")
    @classmethod
    def validate_inputs(cls, values: list[str]) -> list[str]:
        if any(not value.strip() or len(value) > 8000 for value in values):
            raise ValueError("each embedding input must contain 1–8000 characters")
        return values


class OllamaProvider:
    """Small provider boundary for a local Ollama-compatible runtime."""

    def __init__(self) -> None:
        self.base_url = os.getenv("OLLAMA_BASE_URL", "http://ollama:11434").rstrip("/")
        self.transport: httpx.AsyncBaseTransport | None = None

    @staticmethod
    def resolve_model(request: ChatRequest) -> str:
        """Use explicit model override or the catalogue's default for the requested task role."""
        if request.model:
            return request.model
        for model in get_model_catalog():
            if model.get("role") == request.role and isinstance(model.get("ollama_tag"), str):
                return model["ollama_tag"]
        raise HTTPException(status_code=422, detail="No local model is configured for this role")

    @staticmethod
    def _messages_payload(request: ChatRequest) -> list[dict]:
        return [
            message.model_dump(exclude_defaults=True, exclude_none=True)
            for message in request.messages
        ]

    @staticmethod
    def resolve_installed_name(model: str, installed_models: list[dict]) -> str:
        """Resolve Ollama's implicit :latest alias without accepting an uninstalled model."""
        names = {
            item["name"] for item in installed_models
            if isinstance(item, dict) and isinstance(item.get("name"), str)
        }
        if model in names:
            return model
        latest_alias = f"{model}:latest" if ":" not in model else model
        if latest_alias in names:
            return latest_alias
        raise HTTPException(status_code=422, detail="Selected model is not installed in Ollama")

    async def list_models(self) -> list[dict]:
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=2.0), transport=self.transport) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                payload = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=503, detail="Ollama model service is unavailable") from exc
        models = payload.get("models", []) if isinstance(payload, dict) else []
        result = []
        for item in models:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if isinstance(name, str) and _MODEL_NAME.fullmatch(name):
                result.append({
                    "name": name,
                    "size": item.get("size") if isinstance(item.get("size"), int) else None,
                    "modified_at": item.get("modified_at") if isinstance(item.get("modified_at"), str) else None,
                })
        return result

    async def embed(self, request: EmbeddingRequest) -> dict:
        catalog_model = next(
            (item for item in get_model_catalog() if item.get("role") == "embeddings"),
            None,
        )
        model = request.model or (catalog_model.get("ollama_tag") if catalog_model else None)
        if not isinstance(model, str):
            raise HTTPException(status_code=422, detail="No local embeddings model is configured")
        installed = await self.list_models()
        model = self.resolve_installed_name(model, installed)
        payload = {"model": model, "input": request.input}
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(60.0, connect=3.0), transport=self.transport) as client:
                response = await client.post(f"{self.base_url}/api/embed", json=payload)
                response.raise_for_status()
                result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="Ollama embeddings request failed") from exc
        vectors = result.get("embeddings") if isinstance(result, dict) else None
        if not isinstance(vectors, list) or len(vectors) != len(request.input):
            raise HTTPException(status_code=502, detail="Ollama returned invalid embedding vectors")
        if any(not isinstance(vector, list) or not vector or any(not isinstance(v, (int, float)) for v in vector) for vector in vectors):
            raise HTTPException(status_code=502, detail="Ollama returned invalid embedding vectors")
        dimensions = len(vectors[0])
        if any(len(vector) != dimensions for vector in vectors):
            raise HTTPException(status_code=502, detail="Ollama returned inconsistent embedding dimensions")
        return {"model": result.get("model", model), "embeddings": vectors, "dimensions": dimensions}

    async def chat(self, request: ChatRequest) -> dict:
        model = self.resolve_model(request)
        models = await self.list_models()
        model = self.resolve_installed_name(model, models)
        payload = {
            "model": model,
            "messages": self._messages_payload(request),
            "stream": False,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.num_predict,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=3.0), transport=self.transport) as client:
                response = await client.post(f"{self.base_url}/api/chat", json=payload)
                response.raise_for_status()
                result = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(status_code=502, detail="Ollama chat request failed") from exc
        message = result.get("message") if isinstance(result, dict) else None
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            raise HTTPException(status_code=502, detail="Ollama returned an invalid chat response")
        return {
            "model": result.get("model", model),
            "role": request.role,
            "message": {"role": "assistant", "content": message["content"]},
            "done": result.get("done") is True,
            "total_duration": result.get("total_duration"),
            "prompt_eval_count": result.get("prompt_eval_count"),
            "eval_count": result.get("eval_count"),
        }

    async def stream_chat(self, request: ChatRequest):
        model = self.resolve_model(request)
        models = await self.list_models()
        if model not in {item["name"] for item in models}:
            raise HTTPException(status_code=422, detail="Selected model is not installed in Ollama")
        payload = {
            "model": model,
            "messages": self._messages_payload(request),
            "stream": True,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.num_predict,
            },
        }
        client = httpx.AsyncClient(
            timeout=httpx.Timeout(125.0, connect=3.0),
            transport=self.transport,
        )
        try:
            upstream = await client.send(
                client.build_request("POST", f"{self.base_url}/api/chat", json=payload),
                stream=True,
            )
            upstream.raise_for_status()
        except httpx.HTTPError as exc:
            await client.aclose()
            raise HTTPException(status_code=502, detail="Ollama stream request failed") from exc

        async def chunks():
            completed = False
            try:
                async for line in upstream.aiter_lines():
                    if not line:
                        continue
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        yield json.dumps({"error": "Ollama returned an invalid stream event"}) + "\n"
                        return
                    message = event.get("message") if isinstance(event, dict) else None
                    content = message.get("content") if isinstance(message, dict) else None
                    if isinstance(content, str) and content:
                        yield json.dumps({"content": content, "done": False}) + "\n"
                    if isinstance(event, dict) and event.get("done") is True:
                        completed = True
                        yield json.dumps({
                            "content": "", "done": True,
                            "model": event.get("model", model),
                            "role": request.role,
                        }) + "\n"
                        return
                if not completed:
                    yield json.dumps({"error": "Ollama stream ended before completion"}) + "\n"
            except httpx.HTTPError:
                yield json.dumps({"error": "Ollama stream was interrupted"}) + "\n"
            finally:
                await upstream.aclose()
                await client.aclose()

        return chunks()


provider = OllamaProvider()


@router.get("")
async def list_models(_: str = Depends(authenticated_user)) -> dict:
    models = await provider.list_models()
    return {"provider": "ollama", "available": True, "models": models}


@router.post("/embeddings")
async def embeddings(request: EmbeddingRequest, _: str = Depends(authenticated_user)) -> dict:
    return await provider.embed(request)


@router.post("/chat")
async def chat(request: ChatRequest, _: str = Depends(authenticated_user)) -> dict:
    return await provider.chat(request)


@router.post("/chat/stream")
async def stream_chat(request: ChatRequest, _: str = Depends(authenticated_user)):
    stream = await provider.stream_chat(request)
    return StreamingResponse(
        stream,
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
