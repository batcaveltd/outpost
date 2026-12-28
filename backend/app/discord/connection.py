"""Connecting Outpost to Discord (R1 to R3, R6): the secret, the server and channel, and the
linked account, kept in the one `network_discord_connection` row.

The steps, each a service function the routes call:

1. `save_secret` checks the bot token with Discord and stores it. Saving again replaces it.
2. `list_channels` and `set_connection` pick the server and channel; each call issues a new
   one-time code for step 3.
3. `link_account` finds the code in the channel's recent messages and links its author.

`disconnect` deletes the row. No function returns the token (R3).
"""

import secrets
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.discord.client import DiscordClient, DiscordNotFound, Named
from app.discord.models import DiscordConnection
from app.discord.unreachable import unreachable_since

SECRET_MAX = 200
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


class DiscordNamed(BaseModel):
    id: str
    name: str


class DiscordState(BaseModel):
    """What the Discord card shows (R2). Never the secret: only when it was saved."""

    status: Literal["not_connected", "connected"]
    secret_saved_at: datetime | None
    server: DiscordNamed | None
    channel: DiscordNamed | None
    account: DiscordNamed | None
    # The code to post in the channel for Link, while one is waiting.
    link_code: str | None
    web_url: str | None
    connected_at: datetime | None
    last_delivered_at: datetime | None
    # Since when Discord has not been reachable (R50); null while it is.
    unreachable_since: datetime | None


class SecretSaved(BaseModel):
    state: DiscordState
    # The servers the bot is in, for step 2.
    servers: list[DiscordNamed]


class ChannelList(BaseModel):
    channels: list[DiscordNamed]


class SecretBody(BaseModel):
    """`secret` defaults to blank so that no shape of body makes a 422 echo what was sent:
    the route checks it and answers with a fixed message (R3)."""

    secret: str = ""


class ConnectionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    server_id: str
    channel_id: str
    # The browser's origin, such as http://192.168.1.10:8080: the base of Open in Outpost links.
    web_url: str

    @field_validator("web_url")
    @classmethod
    def _origin(cls, value: str) -> str:
        value = value.strip()
        parts = urlsplit(value)
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
            or len(value) > 2048
        ):
            raise ValueError("Use the address Outpost is opened at, such as http://192.168.1.10")
        return value.rstrip("/")


class NoSecret(Exception):
    """Step 1 is not done: no secret is saved."""


class NoChannel(Exception):
    """Step 2 is not done: no channel is chosen."""


class NoCode(Exception):
    """No one-time code is waiting to be posted."""


class CodeNotFound(Exception):
    def __init__(self, code: str, channel: str) -> None:
        super().__init__(
            f"No recent message in #{channel} holds the code {code}. Post it there, then Link."
        )


class ConnectionInvalid(Exception):
    """The server and channel do not belong together, or the bot cannot see them."""


def validate_secret(secret: str) -> str:
    secret = secret.strip()
    if not secret or len(secret) > SECRET_MAX or any(c.isspace() for c in secret):
        raise ValueError("Paste the bot's token from Discord's Developer Portal")
    return secret


def _connection(session: Session) -> DiscordConnection | None:
    return session.scalar(select(DiscordConnection))


def _named(id_: str | None, name: str | None) -> DiscordNamed | None:
    return DiscordNamed(id=id_, name=name) if id_ is not None and name is not None else None


def _state(session: Session, row: DiscordConnection | None) -> DiscordState:
    if row is None:
        return DiscordState(
            status="not_connected",
            secret_saved_at=None,
            server=None,
            channel=None,
            account=None,
            link_code=None,
            web_url=None,
            connected_at=None,
            last_delivered_at=None,
            unreachable_since=None,
        )
    return DiscordState(
        status="connected" if row.account_id is not None else "not_connected",
        secret_saved_at=row.token_saved_at,
        server=_named(row.server_id, row.server_name),
        channel=_named(row.channel_id, row.channel_name),
        account=_named(row.account_id, row.account_name),
        link_code=row.link_code,
        web_url=row.web_url,
        connected_at=row.connected_at,
        last_delivered_at=row.last_delivered_at,
        unreachable_since=unreachable_since(session),
    )


def _out(items: list[Named]) -> list[DiscordNamed]:
    return [DiscordNamed(id=item.id, name=item.name) for item in items]


def new_code() -> str:
    letters = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
    return f"{letters[:3]}-{letters[3:]}"


def _forget_server(row: DiscordConnection) -> None:
    row.server_id = row.server_name = None
    _forget_channel(row)


def _forget_channel(row: DiscordConnection) -> None:
    row.channel_id = row.channel_name = row.web_url = None
    _forget_account(row)


def _forget_account(row: DiscordConnection) -> None:
    row.account_id = row.account_name = None
    row.connected_at = None
    row.link_code = None


def read_state(session: Session) -> DiscordState:
    return _state(session, _connection(session))


def save_secret(session: Session, client: DiscordClient, secret: str, now: datetime) -> SecretSaved:
    """Check the secret with Discord and store it, replacing any saved one. The server,
    channel and account are kept while the new bot is still in that server."""
    servers = client.servers(secret)
    row = _connection(session)
    if row is None:
        row = DiscordConnection(bot_token=secret, token_saved_at=now)
        session.add(row)
    row.bot_token = secret
    row.token_saved_at = now
    if row.server_id is not None:
        current = next((s for s in servers if s.id == row.server_id), None)
        if current is None:
            _forget_server(row)
        else:
            row.server_name = current.name
    session.flush()
    return SecretSaved(state=_state(session, row), servers=_out(servers))


def _with_secret(session: Session) -> DiscordConnection:
    row = _connection(session)
    if row is None:
        raise NoSecret
    return row


def list_channels(session: Session, client: DiscordClient, server_id: str) -> ChannelList:
    row = _with_secret(session)
    return ChannelList(channels=_out(client.channels(row.bot_token, server_id)))


def set_connection(session: Session, client: DiscordClient, body: ConnectionBody) -> DiscordState:
    """Choose the server and channel and issue a new code for Link. Changing only the
    channel keeps the linked account; changing the server drops it."""
    row = _with_secret(session)
    server = next((s for s in client.servers(row.bot_token) if s.id == body.server_id), None)
    if server is None:
        raise ConnectionInvalid("The bot is not in that server")
    try:
        channels = client.channels(row.bot_token, server.id)
    except DiscordNotFound as error:
        raise ConnectionInvalid("The bot cannot see that server's channels") from error
    channel = next((c for c in channels if c.id == body.channel_id), None)
    if channel is None:
        raise ConnectionInvalid("That channel is not a text channel in that server")
    if row.server_id != server.id:
        _forget_account(row)
    row.server_id, row.server_name = server.id, server.name
    row.channel_id, row.channel_name = channel.id, channel.name
    row.web_url = body.web_url
    row.link_code = new_code()
    session.flush()
    return _state(session, row)


def link_account(session: Session, client: DiscordClient, now: datetime) -> DiscordState:
    """Link the account that posted the waiting code in the channel (R1, PLAN-0002 Q2)."""
    row = _with_secret(session)
    if row.channel_id is None or row.channel_name is None:
        raise NoChannel
    if row.link_code is None:
        raise NoCode
    author = client.author_of(row.bot_token, row.channel_id, row.link_code)
    if author is None:
        raise CodeNotFound(row.link_code, row.channel_name)
    row.account_id, row.account_name = author.id, author.name
    row.link_code = None
    if row.connected_at is None:
        row.connected_at = now
    session.flush()
    return _state(session, row)


def disconnect(session: Session) -> None:
    """Delete the secret and the connection (R6). Nothing more is posted to Discord."""
    session.execute(delete(DiscordConnection))
    session.flush()
