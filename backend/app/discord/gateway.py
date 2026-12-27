"""Discord's Gateway: the one websocket Outpost opens out to Discord, on which button presses
and form submissions arrive (R8, PLAN-0002 Q1).

It covers what Outpost needs and nothing more: identify with three intents (servers, server
messages and message content; no direct messages, no members), heartbeat, resume after a
reconnect, and hand each event to a dispatcher. `Gateway.run_session` is one connection;
`run` keeps one open while Discord is connected in Settings.

The clock, the heartbeat jitter and the connect function are injected, so tests run it
against a scripted websocket server without waiting on time.
"""

import json
import logging
import random
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any, Protocol

from websockets.exceptions import ConnectionClosed, WebSocketException
from websockets.sync.client import connect as ws_connect

log = logging.getLogger(__name__)

GATEWAY_URL = "wss://gateway.discord.gg/?v=10&encoding=json"
QUERY = "/?v=10&encoding=json"

GUILDS = 1 << 0
GUILD_MESSAGES = 1 << 9
MESSAGE_CONTENT = 1 << 15
INTENTS = GUILDS | GUILD_MESSAGES | MESSAGE_CONTENT

DISPATCH = 0
HEARTBEAT = 1
IDENTIFY = 2
RESUME = 6
RECONNECT = 7
INVALID_SESSION = 9
HELLO = 10
HEARTBEAT_ACK = 11

HELLO_SECONDS = 30.0
# Close codes after which Discord will not take the connection again as it is: the token was
# rejected, or the intents are not allowed (the owner must switch on Message Content).
FATAL_CLOSE_CODES = {4004: "the secret", 4013: "the intents", 4014: "the intents"}


class GatewayRefused(Exception):
    """Discord refused the connection for a reason reconnecting will not fix."""


class Socket(Protocol):
    def recv(self, timeout: float | None = None) -> str | bytes: ...

    def send(self, message: str) -> None: ...


type Connect = Callable[[str], AbstractContextManager[Socket]]
type Dispatch = Callable[[str, dict[str, Any]], None]


def _connect(url: str) -> AbstractContextManager[Socket]:
    return ws_connect(url, max_size=2**22)


@dataclass
class Gateway:
    token: str
    dispatch: Dispatch
    connect: Connect = _connect
    clock: Callable[[], float] = time.monotonic
    jitter: Callable[[], float] = random.random
    url: str = GATEWAY_URL
    session_id: str | None = None
    resume_url: str | None = None
    seq: int | None = None

    def _send(self, ws: Socket, op: int, data: object) -> None:
        ws.send(json.dumps({"op": op, "d": data}))

    def _identify(self, ws: Socket) -> None:
        self._send(
            ws,
            IDENTIFY,
            {
                "token": self.token,
                "intents": INTENTS,
                "properties": {"os": "linux", "browser": "outpost", "device": "outpost"},
            },
        )

    def forget(self) -> None:
        self.session_id = self.resume_url = self.seq = None

    def run_session(self, stop: Callable[[], bool] = lambda: False) -> bool:
        """Connect once and read events until the connection ends or `stop()` is true.
        Returns whether the next connection may resume this session. Raises
        `GatewayRefused`, and what the connect function raises."""
        resuming = self.session_id is not None and self.resume_url is not None
        url = f"{self.resume_url.rstrip('/')}{QUERY}" if resuming and self.resume_url else self.url
        try:
            with self.connect(url) as ws:
                return self._read(ws, resuming, stop)
        except ConnectionClosed as closed:
            code = closed.rcvd.code if closed.rcvd is not None else None
            if code in FATAL_CLOSE_CODES:
                self.forget()
                raise GatewayRefused(
                    f"Discord closed the Gateway ({code}): check {FATAL_CLOSE_CODES[code]}"
                ) from closed
            return self.session_id is not None

    def _read(self, ws: Socket, resuming: bool, stop: Callable[[], bool]) -> bool:
        hello = json.loads(ws.recv(timeout=HELLO_SECONDS))
        if hello.get("op") != HELLO:
            raise WebSocketException("Discord did not say hello")
        interval = float(hello["d"]["heartbeat_interval"]) / 1000
        if resuming:
            self._send(
                ws, RESUME, {"token": self.token, "session_id": self.session_id, "seq": self.seq}
            )
        else:
            self._identify(ws)
        next_beat = self.clock() + interval * self.jitter()
        acked = True
        while not stop():
            try:
                raw = ws.recv(timeout=max(0.0, next_beat - self.clock()))
            except TimeoutError:
                if not acked:
                    # No answer to the last heartbeat: the connection is dead. Resume.
                    return True
                self._send(ws, HEARTBEAT, self.seq)
                acked = False
                next_beat = self.clock() + interval
                continue
            event = json.loads(raw)
            op = event.get("op")
            if event.get("s") is not None:
                self.seq = int(event["s"])
            if op == DISPATCH:
                name, data = str(event.get("t")), event.get("d") or {}
                if name == "READY":
                    self.session_id = data.get("session_id")
                    self.resume_url = data.get("resume_gateway_url")
                self.dispatch(name, data)
            elif op == HEARTBEAT:
                self._send(ws, HEARTBEAT, self.seq)
            elif op == HEARTBEAT_ACK:
                acked = True
            elif op == RECONNECT:
                return True
            elif op == INVALID_SESSION:
                if not event.get("d"):
                    self.forget()
                return bool(event.get("d"))
        return self.session_id is not None


type TokenNow = Callable[[], str | None]
type Sleep = Callable[[float], None]

RETRY_SECONDS = 5.0
REFUSED_SECONDS = 60.0


def _one_session(gateway: Gateway, token_now: TokenNow) -> None:
    """One connection, ended early when the secret is replaced or Discord disconnected."""
    if not gateway.run_session(stop=lambda: token_now() != gateway.token):
        gateway.forget()


def run(
    token_now: TokenNow,
    dispatch: Dispatch,
    sleep: Sleep = time.sleep,
    connect: Connect = _connect,
    keep_going: Callable[[], bool] = lambda: True,
) -> None:
    """Keep one Gateway connection open while Discord is connected; reconnect, resuming
    when Discord allows it. A new secret or a disconnect ends the session."""
    gateway: Gateway | None = None
    while keep_going():
        token = token_now()
        if token is None:
            gateway = None
            sleep(RETRY_SECONDS)
            continue
        if gateway is None or gateway.token != token:
            gateway = Gateway(token, dispatch, connect=connect)
        try:
            _one_session(gateway, token_now)
        except GatewayRefused as error:
            log.warning("%s", error)
            sleep(REFUSED_SECONDS)
        except (OSError, TimeoutError, WebSocketException, ValueError, KeyError) as error:
            log.warning("Gateway connection lost: %s", type(error).__name__)
            sleep(RETRY_SECONDS)
