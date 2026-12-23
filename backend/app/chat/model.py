"""The language model chat asks: Qwen, served by Ollama on the home machine (PLAN-0001 Q3).

`ChatModel.reply` is the one call: messages and tool definitions in, the model's text and
tool calls out, over Ollama's `/api/chat` with `httpx`. Tests build a `ChatModel` on an
`httpx.Client` with a `MockTransport` and replay fixed tool-call sequences.
"""

import json
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import httpx

from app.config import get_settings


class ModelUnavailable(Exception):
    """The model server could not be reached or did not answer usably."""


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class ModelReply:
    content: str
    tool_calls: list[ToolCall] = field(default_factory=list)


def _arguments(value: object) -> dict[str, Any]:
    # Ollama sends an object; some models send the JSON as a string.
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {}
    return value if isinstance(value, dict) else {}


def parse_reply(body: object) -> ModelReply:
    if not isinstance(body, dict) or not isinstance(body.get("message"), dict):
        raise ModelUnavailable("The model answered in an unexpected shape")
    message = body["message"]
    content = message.get("content")
    calls = []
    for raw in message.get("tool_calls") or []:
        function = raw.get("function") if isinstance(raw, dict) else None
        if isinstance(function, dict) and isinstance(function.get("name"), str):
            calls.append(ToolCall(function["name"], _arguments(function.get("arguments"))))
    return ModelReply(content=content if isinstance(content, str) else "", tool_calls=calls)


class ChatModel:
    def __init__(
        self,
        base_url: str,
        model: str,
        client: httpx.Client | None = None,
        timeout: float = 120.0,
    ) -> None:
        self.url = base_url.rstrip("/") + "/api/chat"
        self.model = model
        self.client = client or httpx.Client(timeout=timeout)

    def reply(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelReply:
        try:
            response = self.client.post(
                self.url,
                json={
                    "model": self.model,
                    "messages": messages,
                    "tools": tools,
                    "stream": False,
                    # Qwen3 thinks by default; answers here come from tool results, not thought.
                    "think": False,
                    "options": {"temperature": 0},
                },
            )
        except httpx.HTTPError as error:
            raise ModelUnavailable(f"The chat model could not be reached: {error}") from error
        if response.is_error:
            raise ModelUnavailable(f"The chat model answered {response.status_code}")
        try:
            body = response.json()
        except ValueError as error:
            raise ModelUnavailable(
                "The chat model answered with something other than JSON"
            ) from error
        return parse_reply(body)


@lru_cache
def default_model() -> ChatModel:
    settings = get_settings()
    return ChatModel(
        settings.chat_model_url, settings.chat_model, timeout=settings.chat_timeout_seconds
    )


def get_chat_model() -> ChatModel:
    """FastAPI dependency; tests override it with a model on a `MockTransport`."""
    return default_model()
