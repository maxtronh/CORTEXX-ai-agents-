import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from model_gateway import ChatMessage, ChatRequest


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
