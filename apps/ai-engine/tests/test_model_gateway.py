import base64
import json
import sys
from unittest.mock import AsyncMock

import httpx
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model_gateway import ChatMessage, ChatRequest, EmbeddingRequest, OllamaProvider


def test_chat_request_accepts_bounded_conversation():
    request = ChatRequest(
        messages=[ChatMessage(role="user", content="Summarize this dataset.")],
    )
    assert request.model is None
    assert request.role == "general"
    assert request.num_predict == 1024


@pytest.mark.parametrize("model", ["", "../secret", "bad model", "x" * 121])
def test_chat_request_rejects_invalid_model_identifiers(model):
    with pytest.raises(ValidationError):
        ChatRequest(model=model, messages=[ChatMessage(role="user", content="hello")])


def test_chat_request_rejects_unbounded_message_lists():
    messages = [ChatMessage(role="user", content=f"message {index}") for index in range(33)]
    with pytest.raises(ValidationError):
        ChatRequest(messages=messages)


def test_chat_request_rejects_empty_messages():
    with pytest.raises(ValidationError):
        ChatRequest(messages=[])


def test_role_routing_uses_curated_local_models():
    provider = OllamaProvider()
    assert provider.resolve_model(ChatRequest(role="general", messages=[ChatMessage(role="user", content="hi")])) == "qwen3:4b"
    assert provider.resolve_model(ChatRequest(role="coding", messages=[ChatMessage(role="user", content="hi")])) == "granite4:micro"


def test_ocr_role_requires_image_payload():
    with pytest.raises(ValidationError):
        ChatRequest(role="document_ocr", messages=[ChatMessage(role="user", content="Read this document")])


def test_ocr_role_accepts_bounded_base64_image():
    image = base64.b64encode(b"fake-image-bytes").decode("ascii")
    request = ChatRequest(
        role="document_ocr",
        messages=[ChatMessage(role="user", content="Extract the text", images=[image])],
    )
    payload = OllamaProvider._messages_payload(request)
    assert payload[0]["images"] == [image]


def test_invalid_image_payload_is_rejected():
    with pytest.raises(ValidationError):
        ChatMessage(role="user", content="Read this", images=["not-base64"])


def test_images_are_restricted_to_document_ocr_role():
    image = base64.b64encode(b"fake-image-bytes").decode("ascii")
    with pytest.raises(ValidationError):
        ChatRequest(role="general", messages=[ChatMessage(role="user", content="Read this", images=[image])])


def test_ollama_latest_alias_is_resolved():
    provider = OllamaProvider()
    assert provider.resolve_installed_name("glm-ocr", [{"name": "glm-ocr:latest"}]) == "glm-ocr:latest"


def test_uninstalled_model_is_rejected():
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        OllamaProvider.resolve_installed_name("qwen3:4b", [{"name": "granite4:micro"}])
    assert error.value.status_code == 422


def test_explicit_model_override_is_preserved():
    provider = OllamaProvider()
    request = ChatRequest(model="custom-local:latest", role="coding", messages=[ChatMessage(role="user", content="hi")])
    assert provider.resolve_model(request) == "custom-local:latest"


@pytest.mark.asyncio
async def test_stream_chat_emits_incremental_content_and_completion():
    def handler(request):
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["stream"] is True
        assert payload["model"] == "qwen3:4b"
        return httpx.Response(
            200,
            content=(
                '{"message":{"content":"Hello "},"done":false}\n'
                '{"message":{"content":"world"},"done":true,"model":"qwen3:4b"}\n'
            ),
        )

    provider = OllamaProvider()
    provider.transport = httpx.MockTransport(handler)
    provider.list_models = AsyncMock(return_value=[{"name": "qwen3:4b"}])
    request = ChatRequest(
        messages=[ChatMessage(role="user", content="Say hello")],
    )
    stream = await provider.stream_chat(request)
    events = [json.loads(line) async for line in stream]

    assert [event.get("content", "") for event in events] == ["Hello ", "world", ""]
    assert events[-1]["done"] is True
    assert events[-1]["model"] == "qwen3:4b"
    assert events[-1]["role"] == "general"


def test_embedding_request_is_bounded():
    request = EmbeddingRequest(input=["first document", "second document"])
    assert len(request.input) == 2


@pytest.mark.parametrize("values", [[], ["  "], ["x" * 8001], ["ok"] * 33])
def test_embedding_request_rejects_invalid_inputs(values):
    with pytest.raises(ValidationError):
        EmbeddingRequest(input=values)


@pytest.mark.asyncio
async def test_embed_uses_catalogue_model_and_validates_dimensions():
    provider = OllamaProvider()
    provider.list_models = AsyncMock(return_value=[{"name": "nomic-embed-text:latest"}])

    def handler(request):
        assert request.url.path == "/api/embed"
        payload = json.loads(request.content)
        assert payload["model"] == "nomic-embed-text:latest"
        assert payload["input"] == ["hello", "world"]
        return httpx.Response(200, json={
            "model": "nomic-embed-text:latest",
            "embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]],
        })

    provider.transport = httpx.MockTransport(handler)
    result = await provider.embed(EmbeddingRequest(input=["hello", "world"]))
    assert result["dimensions"] == 3
    assert len(result["embeddings"]) == 2


@pytest.mark.asyncio
async def test_embed_rejects_inconsistent_dimensions():
    provider = OllamaProvider()
    provider.list_models = AsyncMock(return_value=[{"name": "nomic-embed-text:latest"}])
    provider.transport = httpx.MockTransport(lambda request: httpx.Response(200, json={
        "embeddings": [[0.1, 0.2], [0.3]],
    }))
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as error:
        await provider.embed(EmbeddingRequest(input=["one", "two"]))
    assert error.value.status_code == 502


@pytest.mark.asyncio
async def test_stream_chat_resolves_implicit_latest_alias():
    def handler(request):
        payload = json.loads(request.content)
        assert payload["model"] == "qwen3:latest"
        return httpx.Response(
            200,
            content='{"message":{"content":"ok"},"done":true,"model":"qwen3:latest"}\\n',
        )

    provider = OllamaProvider()
    provider.transport = httpx.MockTransport(handler)
    provider.list_models = AsyncMock(return_value=[{"name": "qwen3:latest"}])
    request = ChatRequest(
        model="qwen3",
        messages=[ChatMessage(role="user", content="Say ok")],
    )
    stream = await provider.stream_chat(request)
    events = [json.loads(line) async for line in stream]
    assert events[-1]["done"] is True
