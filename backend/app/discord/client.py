"""Outpost's calls to Discord's REST API, as the bot whose token is the connection secret (R3).

`DiscordClient` is the seam: `HttpDiscordClient` talks to Discord, `FakeDiscordClient` stands
in for it in development (`DISCORD_CLIENT=fake`). Tests build `HttpDiscordClient` on an
`httpx.Client` with a `MockTransport`, as the ntfy tests do.

The token is passed to each call, never kept, and never put in a log record or an error
message: only the `Authorization` header carries it.
"""

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.config import get_settings

API = "https://discord.com/api/v10"
TIMEOUT_SECONDS = 10.0
# How far back Link looks for the one-time code in the channel.
RECENT_MESSAGES = 50
# Discord's channel type for a text channel in a server.
GUILD_TEXT = 0

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Named:
    """A Discord server, channel or account: its snowflake id and the name Discord gives it."""

    id: str
    name: str


class DiscordError(Exception):
    """Discord did not do what was asked. The message is safe to show and to log."""


class DiscordRejected(DiscordError):
    """Discord does not accept the token (401)."""


class DiscordNotFound(DiscordError):
    """The server or channel is unknown to the bot, or the bot may not see it (403, 404)."""


class DiscordUnreachable(DiscordError):
    """No usable answer: a connection error, a timeout or a 5xx."""


class DiscordClient(Protocol):
    def servers(self, token: str) -> list[Named]:
        """The servers the bot is in. Raises `DiscordRejected` for a bad token."""
        ...

    def channels(self, token: str, server_id: str) -> list[Named]:
        """The text channels of one server."""
        ...

    def author_of(self, token: str, channel_id: str, text: str) -> Named | None:
        """The account that posted `text` in one of the channel's recent messages, if any.
        Messages from bots are ignored."""
        ...


class HttpDiscordClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(base_url=API, timeout=TIMEOUT_SECONDS)

    def _get(self, token: str, path: str, params: dict[str, int] | None = None) -> object:
        try:
            response = self.client.get(
                path,
                params=params,
                headers={
                    "Authorization": f"Bot {token}",
                    "User-Agent": "DiscordBot (outpost, 0.1)",
                },
            )
        except httpx.HTTPError as error:
            # The exception's text names the URL only; the header holding the token is not in it.
            log.warning("Discord could not be reached: %s", type(error).__name__)
            raise DiscordUnreachable("Discord could not be reached") from error
        if response.status_code == 401:
            raise DiscordRejected("Discord did not accept this secret")
        if response.status_code in (403, 404):
            raise DiscordNotFound(f"Discord answered {response.status_code}")
        if response.is_error:
            log.warning("Discord answered %s for %s", response.status_code, path)
            raise DiscordUnreachable(f"Discord answered {response.status_code}")
        try:
            return response.json()
        except ValueError as error:
            raise DiscordUnreachable("Discord answered in an unexpected shape") from error

    def servers(self, token: str) -> list[Named]:
        return [_named(item, "name") for item in _items(self._get(token, "/users/@me/guilds"))]

    def channels(self, token: str, server_id: str) -> list[Named]:
        items = _items(self._get(token, f"/guilds/{server_id}/channels"))
        text = [item for item in items if item.get("type") == GUILD_TEXT]
        text.sort(key=lambda item: (_int(item.get("position")), str(item.get("name"))))
        return [_named(item, "name") for item in text]

    def author_of(self, token: str, channel_id: str, text: str) -> Named | None:
        params = {"limit": RECENT_MESSAGES}
        for message in _items(self._get(token, f"/channels/{channel_id}/messages", params)):
            author = message.get("author")
            content = message.get("content")
            if not isinstance(author, dict) or author.get("bot") or not isinstance(content, str):
                continue
            if text.casefold() in content.casefold():
                shown = author.get("global_name") or author.get("username")
                return Named(str(author.get("id")), str(shown))
        return None


def _items(body: object) -> list[dict[str, object]]:
    if not isinstance(body, list):
        raise DiscordUnreachable("Discord answered in an unexpected shape")
    return [item for item in body if isinstance(item, dict)]


def _named(item: dict[str, object], key: str) -> Named:
    return Named(str(item.get("id")), str(item.get(key)))


def _int(value: object) -> int:
    return value if isinstance(value, int) else 0


class FakeDiscordClient:
    """Development's Discord: server Home, channel network, and a channel in which chris has
    always just posted the code. Its one accepted secret is `outpost-dev`, a dev fixture."""

    SECRET = "outpost-dev"
    SERVER = Named("100000000000000001", "Home")
    CHANNEL = Named("200000000000000001", "network")
    ACCOUNT = Named("300000000000000001", "chris")

    def _check(self, token: str) -> None:
        if token != self.SECRET:
            raise DiscordRejected("Discord did not accept this secret")

    def servers(self, token: str) -> list[Named]:
        self._check(token)
        return [self.SERVER]

    def channels(self, token: str, server_id: str) -> list[Named]:
        self._check(token)
        if server_id != self.SERVER.id:
            raise DiscordNotFound("Discord answered 404")
        return [self.CHANNEL]

    def author_of(self, token: str, channel_id: str, text: str) -> Named | None:
        self._check(token)
        if channel_id != self.CHANNEL.id:
            raise DiscordNotFound("Discord answered 404")
        return self.ACCOUNT


def default_client() -> DiscordClient:
    return FakeDiscordClient() if get_settings().discord_client == "fake" else HttpDiscordClient()
