import json
import sys

import httpx
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model_gateway import ChatMessage, ChatRequest, OllamaProvider


def test_chat_request_accepts_bounded_conversation():
    request = ChatRequest(
        model="qwen2.5:3b",
        messages=[ChatMessage(role="user", content="Summarize this dataset.")],
    )
    assert request.model == "qwen2.5:3b"
    assert request.num_predict == 1024


@pytest.mark.parametrize("model", ["", "../secret", "bad model", "x" * 121])
def test_chat_request_rejects_invalid_model_identifiers(model):
    with pytest.raises(ValidationError):
        ChatRequest(model=model, messages=[ChatMessage(role="user", content="hello")])


def test_chat_request_rejects_unbounded_message_lists():
    messages = [ChatMessage(role="user", content=f"message {index}") for index in range(33)]
    with pytest.raises(ValidationError):
        ChatRequest(model="qwen2.5:3b", messages=messages)


def test_chat_request_rejects_empty_messages():
    with pytest.raises(ValidationError):
        ChatRequest(model="qwen2.5:3b", messages=[])


@pytest.mark.asyncio
async def test_stream_chat_emits_incremental_content_and_completion():
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:3b"}]})
        assert request.url.path == "/api/chat"
        payload = json.loads(request.content)
        assert payload["stream"] is True
        return httpx.Response(
            200,
            content=(
                '{"message":{"content":"Hello "},"done":false}\\n'
                '{"message":{"content":"world"},"done":true,"model":"qwen2.5:3b"}\\n'
            ),
        )

    provider = OllamaProvider()
    provider.transport = httpx.MockTransport(handler)
    request = ChatRequest(
        model="qwen2.5:3b",
        messages=[ChatMessage(role="user", content="Say hello")],
    )
    stream = await provider.stream_chat(request)
    events = [json.loads(line) async for line in stream]

    assert [event.get("content", "") for event in events] == ["Hello ", "world", ""]
    assert events[-1]["done"] is True
    assert events[-1]["model"] == "qwen2.5:3b"
