"""Helpers for chat tests: a model stubbed at the HTTP boundary that replays a fixed sequence
of replies, and devices written straight to the database."""

import json
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.chat.model import ChatModel
from app.network.models import Address, Check, Device, StatePeriod

URL = "/api/v1/chat/messages"


def call(tool: str, /, **arguments: Any) -> dict[str, Any]:
    """A model reply that calls one tool."""
    return {
        "message": {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": tool, "arguments": arguments}}],
        }
    }


def say(text: str) -> dict[str, Any]:
    """A model reply with text and no tool call: the end of a turn."""
    return {"message": {"role": "assistant", "content": text}}


class ScriptedModel:
    """Ollama's /api/chat, answering each request with the next scripted reply."""

    def __init__(self, *replies: dict[str, Any], status: int = 200) -> None:
        self.replies = list(replies)
        self.status = status
        self.requests: list[dict[str, Any]] = []

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(json.loads(request.content))
        if self.status != 200:
            return httpx.Response(self.status)
        reply = self.replies.pop(0) if self.replies else say("")
        return httpx.Response(200, json=reply)

    @property
    def model(self) -> ChatModel:
        return ChatModel(
            "http://ollama.test",
            "qwen3:8b",
            httpx.Client(transport=httpx.MockTransport(self._handle)),
        )

    def tool_results(self, request: int = -1) -> list[dict[str, Any]]:
        """What the tools returned to the model, as it saw them in a request."""
        return [
            json.loads(m["content"])
            for m in self.requests[request]["messages"]
            if m["role"] == "tool"
        ]


class Unreachable:
    """A model server that does not answer at all."""

    @property
    def model(self) -> ChatModel:
        def refuse(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused", request=request)

        return ChatModel(
            "http://ollama.test", "qwen3:8b", httpx.Client(transport=httpx.MockTransport(refuse))
        )


def ask(client, text: str) -> list[dict[str, Any]]:
    response = client.post(URL, json={"text": text})
    assert response.status_code == 200, response.text
    return response.json()["messages"]


def add_device(
    db: Session,
    name: str | None,
    mac: str,
    ip: str,
    *,
    state: str = "up",
    watched: bool = True,
    review_state: str = "kept",
    maker: str | None = None,
    reported_name: str | None = None,
    since: datetime | None = None,
) -> Device:
    """A device and its address. Routes read the real clock, so its times are set relative to
    it, with margins far wider than any test's run."""
    now = datetime.now(UTC)
    since = since or now - timedelta(days=40)
    device = Device(
        name=name,
        review_state=review_state,
        watched=watched,
        first_seen_at=since,
        last_seen_at=now - timedelta(minutes=1) if state in ("up", "online") else since,
        state=state,
    )
    db.add(device)
    db.flush()
    db.add(
        Address(
            device_id=device.id,
            hardware_address=mac,
            is_private=False,
            maker=maker,
            reported_name=reported_name,
            ip_address=IPv4Address(ip),
            first_seen_at=since,
            last_seen_at=device.last_seen_at,
        )
    )
    db.add(StatePeriod(device_id=device.id, state=state, started_at=since))
    db.flush()
    return device


def add_check(db: Session, finished: datetime, answering: int) -> Check:
    check = Check(
        network_range="192.168.1.0/24",
        started_at=finished - timedelta(seconds=5),
        finished_at=finished,
        devices_answering=answering,
        outcome="ok",
    )
    db.add(check)
    db.flush()
    return check
