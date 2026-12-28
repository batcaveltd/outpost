"""AC1: the Gateway client identifies with the guild, guild-message and message-content
intents only, heartbeats, resumes, and passes each interaction to its handler.

The client runs against a scripted websocket server in this process. Each script waits for
what the client must send before it sends anything more, and the client's clock is frozen,
so no outcome depends on timing.
"""

import json
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy.orm import sessionmaker
from websockets.sync.server import ServerConnection, serve

from app.discord.gateway import Gateway, GatewayRefused
from app.discord.interactions import NOT_OWNER, dispatcher
from tests.network.conftest import at

from .conftest import INTERACTION_TOKEN, SAM, interaction, outbox
from .scenes import printer_down

WAIT = 5.0
HELLO = {"op": 10, "d": {"heartbeat_interval": 45000}}
INTENTS = (1 << 0) | (1 << 9) | (1 << 15)

type Script = Callable[[ServerConnection, int], None]


def receive(ws: ServerConnection) -> dict[str, Any]:
    return json.loads(ws.recv(timeout=WAIT))


def send(ws: ServerConnection, payload: dict[str, Any]) -> None:
    ws.send(json.dumps(payload))


@contextmanager
def scripted(script: Script) -> Iterator[tuple[str, list[BaseException]]]:
    """A websocket server running `script` for each connection (numbered from 0); yields its
    address and the failures the script raised."""
    failures: list[BaseException] = []
    count = iter(range(100))

    def handler(ws: ServerConnection) -> None:
        try:
            script(ws, next(count))
        except BaseException as error:  # recorded and raised in the test
            failures.append(error)

    server = serve(handler, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.socket.getsockname()[:2]
    try:
        yield f"ws://{host}:{port}", failures
    finally:
        server.shutdown()
        thread.join(WAIT)


def gateway(url: str, events: list[tuple[str, dict[str, Any]]]) -> Gateway:
    return Gateway(
        "bot-token",
        lambda name, data: events.append((name, data)),
        url=url,
        clock=lambda: 0.0,
        jitter=lambda: 1.0,
    )


def ready(url: str) -> dict[str, Any]:
    return {
        "op": 0,
        "s": 1,
        "t": "READY",
        "d": {"session_id": "session-1", "resume_gateway_url": url},
    }


def test_it_identifies_with_three_intents_and_hands_on_each_interaction():
    sent: list[dict[str, Any]] = []
    press = {"id": "1", "token": "t", "type": 3, "data": {"custom_id": "x"}}

    def script(ws: ServerConnection, _: int) -> None:
        send(ws, HELLO)
        sent.append(receive(ws))
        send(ws, ready("ws://unused"))
        send(ws, {"op": 0, "s": 2, "t": "INTERACTION_CREATE", "d": press})
        ws.close()

    events: list[tuple[str, dict[str, Any]]] = []
    with scripted(script) as (url, failures):
        client = gateway(url, events)
        assert client.run_session() is True
    assert failures == []

    [identify] = sent
    assert identify["op"] == 2
    assert identify["d"]["token"] == "bot-token"
    assert identify["d"]["intents"] == INTENTS
    assert [name for name, _ in events] == ["READY", "INTERACTION_CREATE"]
    assert events[1][1] == press
    assert (client.session_id, client.seq) == ("session-1", 2)


def test_it_heartbeats_when_the_interval_is_up():
    sent: list[dict[str, Any]] = []

    def script(ws: ServerConnection, _: int) -> None:
        send(ws, {"op": 10, "d": {"heartbeat_interval": 45000}})
        receive(ws)  # identify
        sent.append(receive(ws))
        send(ws, {"op": 11})
        ws.close()

    with scripted(script) as (url, failures):
        client = gateway(url, [])
        client.jitter = lambda: 0.0  # the first heartbeat is due at once
        client.run_session()
    assert failures == []
    assert sent == [{"op": 1, "d": None}]


def test_it_heartbeats_when_discord_asks():
    sent: list[dict[str, Any]] = []

    def script(ws: ServerConnection, _: int) -> None:
        send(ws, HELLO)
        receive(ws)  # identify
        send(ws, {"op": 0, "s": 7, "t": "GUILD_CREATE", "d": {}})
        send(ws, {"op": 1, "d": None})
        sent.append(receive(ws))
        ws.close()

    with scripted(script) as (url, failures):
        gateway(url, []).run_session()
    assert failures == []
    assert sent == [{"op": 1, "d": 7}]


def test_after_discord_asks_it_to_reconnect_it_resumes_the_session():
    sent: list[dict[str, Any]] = []

    def script(ws: ServerConnection, number: int) -> None:
        send(ws, HELLO)
        sent.append(receive(ws))
        if number == 0:
            send(ws, ready(address[0]))
            send(ws, {"op": 0, "s": 5, "t": "GUILD_CREATE", "d": {}})
            send(ws, {"op": 7, "d": None})
        ws.close()

    address: list[str] = []
    with scripted(script) as (url, failures):
        address.append(url)
        client = gateway(url, [])
        assert client.run_session() is True
        client.run_session()
    assert failures == []

    identify, resume = sent
    assert identify["op"] == 2
    assert resume == {
        "op": 6,
        "d": {"token": "bot-token", "session_id": "session-1", "seq": 5},
    }


def test_an_invalid_session_that_cannot_resume_is_forgotten():
    def script(ws: ServerConnection, _: int) -> None:
        send(ws, HELLO)
        receive(ws)
        send(ws, ready("ws://unused"))
        send(ws, {"op": 9, "d": False})

    with scripted(script) as (url, failures):
        client = gateway(url, [])
        assert client.run_session() is False
    assert failures == []
    assert client.session_id is None


def test_a_refused_secret_stops_with_a_reason():
    def script(ws: ServerConnection, _: int) -> None:
        send(ws, HELLO)
        receive(ws)
        ws.close(4004, "Authentication failed.")

    with scripted(script) as (url, failures), pytest.raises(GatewayRefused, match="secret"):
        gateway(url, []).run_session()
    assert failures == []


def test_the_dispatcher_hands_an_interaction_to_its_handler_and_answers_it(
    db, discord_on, discord_api
):
    printer_down(db, discord_on, discord_api)
    [row] = outbox(db)
    responses: list[tuple[str, str, dict[str, Any]]] = []

    class Client:
        def respond(self, interaction_id: str, token: str, payload: dict[str, Any]) -> None:
            responses.append((interaction_id, token, payload))

    db.flush()
    sessions = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
    dispatch = dispatcher(sessions, Client(), lambda: at(300))
    event = interaction(row.discord_message_id, f"outpost:mute:{row.alert_id}", user=SAM)

    dispatch("MESSAGE_CREATE", {"content": "hello"})
    dispatch("INTERACTION_CREATE", event)

    [(interaction_id, token, payload)] = responses
    assert (interaction_id, token) == (event["id"], INTERACTION_TOKEN)
    assert payload["data"]["content"] == NOT_OWNER


def test_the_rest_client_answers_an_interaction_without_the_bot_token(discord_api):
    import httpx

    from app.discord.client import API, HttpDiscordClient

    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(204)

    client = HttpDiscordClient(httpx.Client(base_url=API, transport=httpx.MockTransport(handle)))
    client.respond("777", "tok", {"type": 4, "data": {"content": "hi"}})

    [request] = seen
    assert request.url.path == "/api/v10/interactions/777/tok/callback"
    assert "Authorization" not in request.headers
    assert json.loads(request.content) == {"type": 4, "data": {"content": "hi"}}
