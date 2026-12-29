"""Button presses and form submissions from the Discord channel (R5, R23 to R31).

`handle` takes one decoded `INTERACTION_CREATE` event and returns the body of Discord's
interaction callback. It runs the same service functions the web and chat call, with source
`discord` and the alert the button sits on:

- Mute 1 hour and Unmute: `mute_device`. False alarm: `mark_false_alarm`.
- Name and keep opens a form; submitting it calls `keep_devices`. Not recognized:
  `mark_not_recognized`. Undo: `undo_change`.

After a change the message is edited in place to say what changed (R26, R28). A press by
any account but the linked one (R29), on a removed device, or for an action that no longer
applies (R30) gets an answer only the presser sees, and changes nothing; the message is
queued for an edit so it catches up with the device as it is now.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.chat.model import ChatModel
from app.chat.models import ChatMessage
from app.chat.service import ChatOff, MessageNotFound, PickInvalid, pick, read_message
from app.discord.actions import Pressed, custom_id, parse_custom_id
from app.discord.channel_chat import (
    ChatPress,
    answer_in_own_transaction,
    parse_chat_custom_id,
    reply_to,
)
from app.discord.client import DiscordClient, DiscordError, Payload
from app.discord.models import DiscordConnection, DiscordMessage
from app.discord.outbox import Gone, connected, render_row
from app.network.activity import mark_false_alarm
from app.network.checks import display_name
from app.network.devices import NAME_MAX, mute_device
from app.network.dns_check import DnsOff, mute_dns
from app.network.dns_state import dns_state
from app.network.models import Activity, Alert, Device
from app.network.review import KeepItem, KeepRequest, keep_devices, mark_not_recognized
from app.network.settings import read_settings
from app.network.undo import UndoNotFound, UndoUnavailable, undo_change
from app.network.words import clock_on

log = logging.getLogger(__name__)

# Interaction types Discord sends.
PING = 1
COMPONENT = 3
MODAL_SUBMIT = 5
# Callback types Outpost answers with.
CHANNEL_MESSAGE = 4
UPDATE_MESSAGE = 7
MODAL = 9
# Message flag: only the person who pressed sees the answer.
EPHEMERAL = 1 << 6
# Form components.
TEXT_INPUT = 4
STRING_SELECT = 3
LABEL = 18
SHORT = 1

MUTE_MINUTES = 60
NOTHING = "Nothing was changed."
NOT_OWNER = f"Only the owner of this Outpost can change things from Discord. {NOTHING}"
NOT_CONNECTED = f"Outpost is not connected to Discord. {NOTHING}"
OTHER_CHANNEL = f"Outpost acts only in its own channel. {NOTHING}"
UNKNOWN = f"Outpost does not know this button. {NOTHING}"
REMOVED = f"This device was removed from Outpost. {NOTHING}"
NO_NAME = f"Give the device a name to keep it. {NOTHING}"
NO_WATCH = f"Choose whether to watch it. {NOTHING}"
FAILED = f"Outpost could not do that just now. {NOTHING}"
CHAT_OFF = f"Chat is off. Turn it on in Settings in Outpost. {NOTHING}"


def private(text: str) -> Payload:
    """An answer only the person who pressed the button sees (R29)."""
    return {
        "type": CHANNEL_MESSAGE,
        "data": {"content": text, "flags": EPHEMERAL, "allowed_mentions": {"parse": []}},
    }


def _user_id(interaction: dict[str, Any]) -> str | None:
    member = interaction.get("member")
    user = member.get("user") if isinstance(member, dict) else interaction.get("user")
    return str(user["id"]) if isinstance(user, dict) and "id" in user else None


def _message_id(interaction: dict[str, Any]) -> str | None:
    message = interaction.get("message")
    return str(message["id"]) if isinstance(message, dict) and "id" in message else None


def _form_values(components: object) -> dict[str, str]:
    """Each field of a submitted form by its `custom_id`: a text input's value or a select's
    one choice, whether Discord wraps them in labels or in action rows."""
    found: dict[str, str] = {}
    stack = [components]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(item)
        elif isinstance(item, dict):
            key = item.get("custom_id")
            if isinstance(key, str):
                if isinstance(item.get("value"), str):
                    found[key] = item["value"]
                elif isinstance(item.get("values"), list) and item["values"]:
                    found[key] = str(item["values"][0])
            stack.extend(v for k, v in item.items() if k in ("components", "component"))
    return found


def _watched(value: str | None) -> bool | None:
    word = (value or "").strip().casefold()
    if word in ("yes", "y", "true", "watch"):
        return True
    if word in ("no", "n", "false"):
        return False
    return None


def keep_form(alert: Alert, device: Device) -> Payload:
    """Name and keep's form (R25): a name, and whether to watch the device."""
    name: dict[str, Any] = {
        "type": TEXT_INPUT,
        "custom_id": "name",
        "style": SHORT,
        "required": True,
        "min_length": 1,
        "max_length": NAME_MAX,
    }
    if device.name:
        name["value"] = device.name
    return {
        "type": MODAL,
        "data": {
            "custom_id": custom_id("keep_form", alert.id),
            "title": "Name and keep this device",
            "components": [
                {"type": LABEL, "label": "Name", "component": name},
                {
                    "type": LABEL,
                    "label": "Watch it",
                    "component": {
                        "type": STRING_SELECT,
                        "custom_id": "watched",
                        "min_values": 1,
                        "max_values": 1,
                        "options": [
                            {"label": "Yes, alert me when it goes down", "value": "yes"},
                            {
                                "label": "No, do not alert me when it goes down",
                                "value": "no",
                                "default": True,
                            },
                        ],
                    },
                },
            ],
        },
    }


def _kept_when(session: Session, device: Device, now: datetime) -> str:
    at = session.scalar(
        select(Activity.at)
        .where(Activity.device_id == device.id, Activity.kind == "device_kept")
        .order_by(Activity.at.desc())
        .limit(1)
    )
    return f" at {clock_on(at, now)}" if at is not None else ""


class _Refused(Exception):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.text = text


def _act(
    session: Session,
    pressed: Pressed,
    interaction: dict[str, Any],
    alert: Alert,
    device: Device,
    now: datetime,
) -> Payload | None:
    """Carry out the press. Returns a callback body to send instead of the edited message
    (the form), None once the change is made; raises `_Refused` when nothing applies."""
    name = display_name(device)
    muted = device.muted_until is not None and device.muted_until > now
    action = pressed.action
    if action == "mute":
        if muted and device.muted_until is not None:
            until = clock_on(device.muted_until, now)
            raise _Refused(f"{name} is already muted until {until}. {NOTHING}")
        mute_device(session, device.id, MUTE_MINUTES, now, "discord", alert.id)
    elif action == "unmute":
        if not muted:
            raise _Refused(f"{name} is not muted. {NOTHING}")
        mute_device(session, device.id, 0, now, "discord", alert.id)
    elif action == "false_alarm":
        if alert.false_alarm_at is not None:
            when = clock_on(alert.false_alarm_at, now)
            raise _Refused(f"This alert was already marked a false alarm at {when}. {NOTHING}")
        mark_false_alarm(session, alert.id, now, "discord")
    elif action in ("keep", "keep_form", "not_recognized"):
        if device.review_state == "kept":
            when = _kept_when(session, device, now)
            raise _Refused(f"This device was already kept as {device.name}{when}. {NOTHING}")
        if action == "keep":
            return keep_form(alert, device)
        if action == "not_recognized":
            if device.review_state == "not_recognized":
                raise _Refused(f"This device was already marked Not recognized. {NOTHING}")
            mark_not_recognized(session, device.id, now, "discord", alert.id)
        else:
            values = _form_values((interaction.get("data") or {}).get("components"))
            watched = _watched(values.get("watched"))
            if watched is None:
                raise _Refused(NO_WATCH)
            try:
                item = KeepItem(id=device.id, name=values.get("name", ""), watched=watched)
            except ValidationError as error:
                raise _Refused(NO_NAME) from error
            keep_devices(session, KeepRequest(devices=[item]), now, "discord", alert.id)
    elif action == "undo" and pressed.entry_id is not None:
        entry = session.get(Activity, pressed.entry_id)
        if entry is not None and entry.alert_id != alert.id:
            raise _Refused(UNKNOWN)
        try:
            undo_change(session, pressed.entry_id, now, "discord")
        except UndoUnavailable as error:
            raise _Refused(f"{error.reason} {NOTHING}") from error
        except UndoNotFound as error:
            raise _Refused(f"Undo is no longer available. {NOTHING}") from error
    else:
        raise _Refused(UNKNOWN)
    return None


def _act_on_dns(session: Session, pressed: Pressed, alert: Alert, now: datetime) -> None:
    """Carry out a press on an alert about the DNS check (PRD-0003 R26)."""
    until = dns_state(session).muted_until
    muted = until is not None and until > now
    try:
        if pressed.action == "mute":
            if muted and until is not None:
                raise _Refused(f"DNS is already muted until {clock_on(until, now)}. {NOTHING}")
            mute_dns(session, MUTE_MINUTES, now, "discord", alert)
        elif pressed.action == "unmute":
            if not muted:
                raise _Refused(f"DNS is not muted. {NOTHING}")
            mute_dns(session, 0, now, "discord", alert)
        elif pressed.action == "false_alarm":
            if alert.false_alarm_at is not None:
                when = clock_on(alert.false_alarm_at, now)
                raise _Refused(f"This alert was already marked a false alarm at {when}. {NOTHING}")
            mark_false_alarm(session, alert.id, now, "discord")
        else:
            raise _Refused(UNKNOWN)
    except DnsOff as error:
        raise _Refused(f"The DNS check is off. {NOTHING}") from error


def _updated(
    session: Session, row: DiscordMessage, connection: DiscordConnection, now: datetime
) -> Payload:
    """The message as it reads after the change, for Discord to put in place (R26)."""
    settings = read_settings(session).values
    try:
        body = render_row(session, row, connection, settings, now, edit=True)
    except Gone:
        return private(REMOVED)
    body.pop("flags", None)
    return {"type": UPDATE_MESSAGE, "data": body}


def _chat_press(
    session: Session,
    pressed: ChatPress,
    message_id: str,
    connection: DiscordConnection,
    now: datetime,
) -> Payload:
    """A button on a chat answer (R36, R37): Undo a change it made, or pick one of the
    devices a request matched, or Neither. The answer is then edited in place; a picked
    device's change is posted as a reply with its own Undo."""
    row = session.scalar(
        select(DiscordMessage).where(
            DiscordMessage.discord_message_id == message_id, DiscordMessage.kind == "chat_reply"
        )
    )
    if row is None or row.chat_message_id != pressed.message_id:
        return private(UNKNOWN)
    if pressed.action == "chat_undo":
        message = session.get_one(ChatMessage, pressed.message_id)
        changes = read_message(session, message).changes
        # Newest first, each that can still be undone.
        undoable = [c.activity_id for c in reversed(changes) if c.undo.available]
        if not undoable:
            reason = next((c.undo.reason for c in changes if c.undo.reason), None)
            return private(f"{reason or 'Undo is no longer available.'} {NOTHING}")
        try:
            for activity_id in undoable:
                undo_change(session, activity_id, now, "discord")
        except UndoUnavailable as error:
            return private(f"{error.reason} {NOTHING}")
        except UndoNotFound:
            return private(f"Undo is no longer available. {NOTHING}")
    else:
        try:
            result = pick(session, pressed.message_id, pressed.target, now, source="discord")
        except ChatOff:
            return private(CHAT_OFF)
        except PickInvalid as error:
            return private(f"{error}. {NOTHING}")
        except MessageNotFound:
            return private(UNKNOWN)
        if pressed.action == "chat_pick":
            reply_to(session, result, message_id, now)
    session.flush()
    settings = read_settings(session).values
    try:
        body = render_row(session, row, connection, settings, now, edit=True)
    except Gone:
        return private(REMOVED)
    return {"type": UPDATE_MESSAGE, "data": body}


def handle(session: Session, interaction: dict[str, Any], now: datetime) -> Payload | None:
    """The answer to one interaction; None for kinds Outpost does not answer."""
    kind = interaction.get("type")
    if kind not in (COMPONENT, MODAL_SUBMIT):
        return None
    connection = connected(session)
    if connection is None:
        return private(NOT_CONNECTED)
    if str(interaction.get("channel_id")) != connection.channel_id:
        return private(OTHER_CHANNEL)
    if _user_id(interaction) != connection.account_id:
        return private(NOT_OWNER)
    data = interaction.get("data") or {}
    raw_id = data.get("custom_id") if isinstance(data, dict) else None
    message_id = _message_id(interaction)
    chat_pressed = parse_chat_custom_id(raw_id)
    if chat_pressed is not None:
        if kind != COMPONENT or message_id is None:
            return private(UNKNOWN)
        return _chat_press(session, chat_pressed, message_id, connection, now)
    pressed = parse_custom_id(raw_id)
    if pressed is None or message_id is None:
        return private(UNKNOWN)
    if (pressed.action == "keep_form") != (kind == MODAL_SUBMIT):
        return private(UNKNOWN)
    row = session.scalar(
        select(DiscordMessage).where(
            DiscordMessage.discord_message_id == message_id, DiscordMessage.kind == "alert"
        )
    )
    if row is None or row.alert_id != pressed.alert_id:
        # The alert went with its device: removing a device deletes its history (R30).
        alert_gone = session.get(Alert, pressed.alert_id) is None
        return private(REMOVED if alert_gone else UNKNOWN)
    alert = session.get_one(Alert, pressed.alert_id)
    entry = session.get(Activity, alert.activity_id) if alert.activity_id else None
    about_dns = entry is not None and entry.kind == "dns_changed"
    device = session.get(Device, entry.device_id) if entry and entry.device_id else None
    if device is None and not about_dns:
        return private(REMOVED)
    instead: Payload | None = None
    try:
        if device is None:
            _act_on_dns(session, pressed, alert, now)
        else:
            instead = _act(session, pressed, interaction, alert, device, now)
    except _Refused as refused:
        # Nothing changed on the device; the message catches up with it (R30).
        row.edit_pending = row.status == "posted"
        session.flush()
        return private(refused.text)
    session.flush()
    if instead is not None:
        return instead
    return _updated(session, row, connection, now)


type Sessions = Callable[[], Session]
type Clock = Callable[[], datetime]


type Later = Callable[[Callable[[], None]], object]


def _now(job: Callable[[], None]) -> None:
    job()


def dispatcher(
    sessions: Sessions,
    client: DiscordClient,
    clock: Clock,
    model: Callable[[], ChatModel] | None = None,
    later: Later = _now,
) -> Callable[[str, dict[str, Any]], None]:
    """What the Gateway calls with each event: an interaction is handled in its own
    transaction, then answered. A message in the channel is handed to `later`, which runs
    the chat answer (`app.discord.channel_chat`) off the Gateway's thread; with no `model`
    messages are not read."""

    def dispatch(name: str, data: dict[str, Any]) -> None:
        if name == "MESSAGE_CREATE" and model is not None:
            later(lambda: answer_in_own_transaction(sessions, model, data, clock))
            return
        if name != "INTERACTION_CREATE":
            return
        try:
            with sessions() as session, session.begin():
                response = handle(session, data, clock())
        except Exception:
            log.exception("interaction not handled")
            response = private(FAILED)
        if response is None:
            return
        try:
            client.respond(str(data.get("id")), str(data.get("token")), response)
        except DiscordError as error:
            log.warning("interaction not answered: %s", error)

    return dispatch
