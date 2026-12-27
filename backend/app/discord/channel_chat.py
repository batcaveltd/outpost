"""Chat in the Discord channel (R32 to R41).

Every message the linked account posts in the chosen channel is a chat question; no mention
is needed (R32). Anything else gets no reply and stores nothing: another account or a bot
(R33), another channel or a direct message (R4), a message that is not plain text, or the
one-time link code. `answer` puts the question through the chat service's `ask` with source
`discord` (R34): the question and answer join the one history marked From Discord (R38), and
the answer is queued for the channel as a `chat_reply` outbox row, a reply to the question.

When the model does not answer, or chat is off in Settings, nothing is stored and one fixed
reply is queued as a `chat_notice` (R40, R41). Alerts and buttons do not go through here,
so they keep working either way.

An answer's buttons name the chat message they belong to: Undo a change (R36), pick one of
several matching devices, or Neither (R37). `app.discord.interactions` handles the presses.
Questions asked in chat in Outpost are never queued (R39): only `answer` queues a reply.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.chat.model import ChatModel, ModelUnavailable
from app.chat.models import ChatMessage
from app.chat.service import (
    TEXT_MAX,
    Ask,
    ChatOff,
    MatchDevice,
    MessageList,
    ask,
    ensure_on,
    read_message,
)
from app.discord import render
from app.discord.client import Payload
from app.discord.models import DiscordConnection, DiscordMessage
from app.discord.outbox import connected

log = logging.getLogger(__name__)

CHAT_OFF = "Chat is off. Turn it on in Settings in Outpost. Alerts and buttons still work."
UNAVAILABLE = "Chat is not available right now. Alerts and buttons still work."
NEITHER = "Neither"

# Discord message types that carry what someone typed: a message, and a reply to one.
TYPED = (0, 19)

PREFIX = "outpost"
CHAT_ACTIONS = ("chat_undo", "chat_pick", "chat_neither")


@dataclass(frozen=True)
class ChatPress:
    """A button on a chat answer: the action, the answer's chat message, and for Pick the
    device picked. Undo takes back every change the answer made."""

    action: str
    message_id: UUID
    target: UUID | None = None


def chat_custom_id(action: str, message_id: UUID, target: UUID | None = None) -> str:
    parts = [PREFIX, action, str(message_id)]
    if target is not None:
        parts.append(str(target))
    return ":".join(parts)


def parse_chat_custom_id(value: object) -> ChatPress | None:
    """The chat button a `custom_id` Outpost made names; None for anything else."""
    if not isinstance(value, str):
        return None
    parts = value.split(":")
    if len(parts) not in (3, 4) or parts[0] != PREFIX or parts[1] not in CHAT_ACTIONS:
        return None
    try:
        message_id = UUID(parts[2])
        target = UUID(parts[3]) if len(parts) == 4 else None
    except ValueError:
        return None
    if (parts[1] == "chat_pick") != (target is not None):
        return None
    return ChatPress(parts[1], message_id, target)


# --- Accepting a message ---------------------------------------------------------------------


def question_in(message: dict[str, Any], connection: DiscordConnection) -> str | None:
    """The question a `MESSAGE_CREATE` asks Outpost, or None when Outpost must not answer it:
    not from the linked account, from a bot, outside the chosen channel, a direct message,
    not typed text, or the link code."""
    author = message.get("author")
    if not isinstance(author, dict) or author.get("bot") or message.get("webhook_id"):
        return None
    if str(author.get("id")) != connection.account_id:
        return None
    if message.get("guild_id") is None or str(message.get("guild_id")) != connection.server_id:
        return None
    if str(message.get("channel_id")) != connection.channel_id:
        return None
    if message.get("type", 0) not in TYPED:
        return None
    content = message.get("content")
    if not isinstance(content, str):
        return None
    if connection.link_code and content.strip() == connection.link_code:
        return None
    try:
        return Ask(text=content.strip()[:TEXT_MAX]).text
    except ValidationError:
        return None


def queue_reply(
    session: Session, answer: ChatMessage, in_reply_to: str | None, now: datetime
) -> DiscordMessage:
    """An answer in the chat history, for the channel. Posted whatever the alerts switch
    says, and not held while Discord cannot be reached."""
    row = DiscordMessage(
        kind="chat_reply",
        chat_message_id=answer.id,
        in_reply_to=in_reply_to,
        status="pending",
        queued_at=now,
    )
    session.add(row)
    session.flush()
    return row


def queue_notice(
    session: Session, text: str, in_reply_to: str | None, now: datetime
) -> DiscordMessage:
    row = DiscordMessage(
        kind="chat_notice", body=text, in_reply_to=in_reply_to, status="pending", queued_at=now
    )
    session.add(row)
    session.flush()
    return row


def answer(
    session: Session, model: ChatModel, message: dict[str, Any], now: datetime
) -> DiscordMessage | None:
    """Answer one message posted in Discord. Returns the reply queued for the channel; None
    when the message is not for Outpost, and then nothing is stored."""
    connection = connected(session)
    if connection is None:
        return None
    text = question_in(message, connection)
    if text is None:
        return None
    in_reply_to = str(message["id"]) if message.get("id") is not None else None
    try:
        ensure_on(session)
        # A savepoint, so a model that does not answer leaves no question behind.
        with session.begin_nested():
            result = ask(session, model, text, now, source="discord")
    except ChatOff:
        return queue_notice(session, CHAT_OFF, in_reply_to, now)
    except ModelUnavailable as error:
        log.warning("chat in Discord not answered: %s", error)
        return queue_notice(session, UNAVAILABLE, in_reply_to, now)
    return reply_to(session, result, in_reply_to, now)


def reply_to(
    session: Session, result: MessageList, in_reply_to: str | None, now: datetime
) -> DiscordMessage:
    """Queue the answer `ask` or `pick` stored, the last of the messages it returns."""
    answered = session.get_one(ChatMessage, result.messages[-1].id)
    return queue_reply(session, answered, in_reply_to, now)


type Sessions = Callable[[], Session]
type Clock = Callable[[], datetime]


def answer_in_own_transaction(
    sessions: Sessions, model: Callable[[], ChatModel], message: dict[str, Any], clock: Clock
) -> None:
    """What the `discord` service runs for each message, away from the Gateway's thread: the
    model may take a minute, and the Gateway must keep its heartbeat."""
    try:
        with sessions() as session, session.begin():
            answer(session, model(), message, clock())
    except Exception:
        log.exception("message in Discord not answered")


# --- Rendering an answer ---------------------------------------------------------------------


class AnswerGone(Exception):
    """The answer's chat message no longer exists."""


def _device_label(device: MatchDevice) -> str:
    return device.name or ", ".join(v for v in ("Unnamed device", device.ip_address) if v)


def render_reply(
    session: Session, row: DiscordMessage, choices: render.Choices, now: datetime
) -> Payload:
    """A `chat_reply` row's message, from the answer as it is now: a picked or declined
    request loses its buttons, and an Undo no longer available says why. Raises
    `AnswerGone`."""
    message = session.get(ChatMessage, row.chat_message_id) if row.chat_message_id else None
    if message is None:
        raise AnswerGone
    read = read_message(session, message)
    raw = message.sources or []
    sources = [render.ChatSource(s["label"], s["link"]) for s in raw if s.get("kind") != "screen"]
    pointer = next((s["link"] for s in raw if s.get("kind") == "screen"), None)
    buttons: list[render.Button] = []
    lines: list[str] = []
    # One Undo takes back every change the answer made that can still be undone (R36).
    if any(change.undo.available for change in read.changes):
        buttons.append(render.Button("Undo", chat_custom_id("chat_undo", message.id)))
    for change in read.changes:
        if not change.undo.available and change.undo.reason and change.undo.reason not in lines:
            lines.append(change.undo.reason)
    link = pointer or (sources[0].link if sources else None)
    if read.changes and link is None:
        link = f"/devices/{read.changes[0].device_id}"
    matches = read.matches
    if matches is not None:
        link = link or "/devices"
        if matches.picked is not None:
            chosen = next((d for d in matches.devices if d.id == matches.picked), None)
            lines.append(f"Picked {_device_label(chosen) if chosen else 'a device'}.")
        elif matches.declined:
            lines.append("Neither. Nothing was changed.")
        else:
            buttons += [
                render.Button(_device_label(d), chat_custom_id("chat_pick", message.id, d.id))
                for d in matches.devices
            ]
            buttons.append(render.Button(NEITHER, chat_custom_id("chat_neither", message.id)))
    return render.chat_reply(
        choices,
        text=message.text,
        now=now,
        sources=sources,
        changes=[
            render.ChatChange(c.device_name, [(v.field, v.before, v.after) for v in c.values])
            for c in read.changes
        ],
        buttons=buttons,
        lines=lines,
        link=link,
    )
