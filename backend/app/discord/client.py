"""Outpost's calls to Discord's REST API, as the bot whose token is the connection secret (R3).

`DiscordClient` is the seam: `HttpDiscordClient` talks to Discord, `FakeDiscordClient` stands
in for it in development (`DISCORD_CLIENT=fake`). Tests build `HttpDiscordClient` on an
`httpx.Client` with a `MockTransport`, as the ntfy tests do.

The token is passed to each call, never kept, and never put in a log record or an error
message: only the `Authorization` header carries it.
"""

import logging
import time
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


class DiscordRateLimited(DiscordError):
    """Discord asked Outpost to wait (429) before trying again."""

    def __init__(self, retry_after: float) -> None:
        super().__init__(f"Discord asked Outpost to wait {retry_after:g} seconds")
        self.retry_after = retry_after


# A message body for Discord's create-message call: content, embeds, components, flags and
# allowed mentions, as `app.discord.render` builds it.
type Payload = dict[str, object]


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

    def post_message(self, token: str, channel_id: str, payload: Payload) -> str:
        """Post a message in the channel; returns the id Discord gave it. Raises
        `DiscordRateLimited` on 429 and `DiscordUnreachable` when Discord does not answer."""
        ...

    def edit_message(self, token: str, channel_id: str, message_id: str, payload: Payload) -> None:
        """Replace a posted message's body. Raises `DiscordNotFound` when the message was
        deleted, and what `post_message` raises."""
        ...

    def respond(self, interaction_id: str, interaction_token: str, payload: Payload) -> None:
        """Answer a button press or form submission (Discord's interaction callback). The
        interaction's own token authorizes it; the bot token is not sent."""
        ...


class HttpDiscordClient:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self.client = client or httpx.Client(base_url=API, timeout=TIMEOUT_SECONDS)

    def _get(self, token: str, path: str, params: dict[str, int] | None = None) -> object:
        return self._request("GET", token, path, params=params)

    def _request(
        self,
        method: str,
        token: str | None,
        path: str,
        params: dict[str, int] | None = None,
        body: Payload | None = None,
    ) -> object:
        headers = {"User-Agent": "DiscordBot (outpost, 0.1)"}
        if token is not None:
            headers["Authorization"] = f"Bot {token}"
        try:
            response = self.client.request(method, path, params=params, json=body, headers=headers)
        except httpx.HTTPError as error:
            # The exception's text names the URL only; the header holding the token is not in it.
            log.warning("Discord could not be reached: %s", type(error).__name__)
            raise DiscordUnreachable("Discord could not be reached") from error
        if response.status_code == 401:
            raise DiscordRejected("Discord did not accept this secret")
        if response.status_code in (403, 404):
            raise DiscordNotFound(f"Discord answered {response.status_code}")
        if response.status_code == 429:
            raise DiscordRateLimited(_retry_after(response))
        if response.is_error:
            log.warning("Discord answered %s for %s", response.status_code, path)
            raise DiscordUnreachable(f"Discord answered {response.status_code}")
        if response.status_code == 204 or not response.content:
            return None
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

    def post_message(self, token: str, channel_id: str, payload: Payload) -> str:
        body = self._request("POST", token, f"/channels/{channel_id}/messages", body=payload)
        if not isinstance(body, dict) or not isinstance(body.get("id"), str):
            raise DiscordUnreachable("Discord answered in an unexpected shape")
        return str(body["id"])

    def edit_message(self, token: str, channel_id: str, message_id: str, payload: Payload) -> None:
        self._request("PATCH", token, f"/channels/{channel_id}/messages/{message_id}", body=payload)

    def respond(self, interaction_id: str, interaction_token: str, payload: Payload) -> None:
        path = f"/interactions/{interaction_id}/{interaction_token}/callback"
        self._request("POST", None, path, body=payload)


def _retry_after(response: httpx.Response) -> float:
    """Seconds Discord asks to wait: the body's `retry_after`, else the header, else one."""
    try:
        value = response.json().get("retry_after")
    except ValueError, AttributeError:
        value = None
    if not isinstance(value, int | float):
        try:
            value = float(response.headers.get("Retry-After", "1"))
        except ValueError:
            value = 1.0
    return max(0.0, float(value))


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

    def __init__(self) -> None:
        # What `post_message` was asked to post, oldest first.
        self.posted: list[Payload] = []
        # What `edit_message` was asked to change: (message id, new body), oldest first.
        self.edited: list[tuple[str, Payload]] = []
        # What `respond` was asked to answer: (interaction id, body), oldest first.
        self.responses: list[tuple[str, Payload]] = []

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

    def post_message(self, token: str, channel_id: str, payload: Payload) -> str:
        """Log the message instead of posting it; its id counts up from a fixed start."""
        self._check(token)
        if channel_id != self.CHANNEL.id:
            raise DiscordNotFound("Discord answered 404")
        self.posted.append(payload)
        # The dev `discord` service runs for days; keep only the latest.
        del self.posted[:-100]
        embeds = payload.get("embeds")
        title = ""
        if isinstance(embeds, list) and embeds and isinstance(embeds[0], dict):
            title = str(embeds[0].get("title", ""))
        log.info("fake Discord: posted to #%s: %s", self.CHANNEL.name, title)
        # Unique across restarts, as Discord's snowflakes are.
        return str(time.time_ns())

    def edit_message(self, token: str, channel_id: str, message_id: str, payload: Payload) -> None:
        """Log the edit instead of making it."""
        self._check(token)
        if channel_id != self.CHANNEL.id:
            raise DiscordNotFound("Discord answered 404")
        self.edited.append((message_id, payload))
        del self.edited[:-100]
        log.info("fake Discord: edited message %s in #%s", message_id, self.CHANNEL.name)

    def respond(self, interaction_id: str, interaction_token: str, payload: Payload) -> None:
        """Log the answer instead of sending it. The fake has no Gateway, so this is only
        reached when a test or a script hands an interaction to the handler."""
        self.responses.append((interaction_id, payload))
        del self.responses[:-100]
        log.info("fake Discord: answered interaction %s", interaction_id)


def default_client() -> DiscordClient:
    return FakeDiscordClient() if get_settings().discord_client == "fake" else HttpDiscordClient()
