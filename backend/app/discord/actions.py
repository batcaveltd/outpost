"""What an alert's Discord message offers, and what it says about changes made from it
(R23 to R28, R31), worked out from the records as they are now.

- A Down or repeated alert has Mute 1 hour (Unmute while the device is muted, with when the
  mute ends, R28) and False alarm until the alert is marked one. Once the outage is over the
  message is edited and loses Mute (R19).
- A new-device alert has Name and keep and Not recognized while the device is New, and points
  to Review for merging (R31). A Not recognized rejoin alert has Name and keep.
- The latest change made from the message's buttons is written under it: what changed,
  which account did it and when (R26), with Undo while Undo is available, and why not once
  it is not (R27).

A button's `custom_id` names the action and the alert, and for Undo the change.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.discord.render import Actions, Button
from app.network.dns_state import dns_state
from app.network.models import Activity, Alert, Device
from app.network.undo import UndoState, undo_states
from app.network.words import clock_on

PREFIX = "outpost"
ACTIONS = ("mute", "unmute", "false_alarm", "keep", "keep_form", "not_recognized", "undo")
REVIEW_POINTER = "If it is a device you already have, merge it in Review in Outpost."


@dataclass(frozen=True)
class Pressed:
    action: str
    alert_id: UUID
    # The change an Undo button takes back.
    entry_id: UUID | None = None


def custom_id(action: str, alert_id: UUID, entry_id: UUID | None = None) -> str:
    parts = [PREFIX, action, str(alert_id)]
    if entry_id is not None:
        parts.append(str(entry_id))
    return ":".join(parts)


def parse_custom_id(value: object) -> Pressed | None:
    """The action a `custom_id` Outpost made names; None for anything else."""
    if not isinstance(value, str):
        return None
    parts = value.split(":")
    if len(parts) not in (3, 4) or parts[0] != PREFIX or parts[1] not in ACTIONS:
        return None
    try:
        alert_id = UUID(parts[2])
        entry_id = UUID(parts[3]) if len(parts) == 4 else None
    except ValueError:
        return None
    if (parts[1] == "undo") != (entry_id is not None):
        return None
    return Pressed(parts[1], alert_id, entry_id)


def latest_discord_changes(session: Session, alert_ids: list[UUID]) -> dict[UUID, Activity]:
    """The latest change made from Discord about each alert."""
    if not alert_ids:
        return {}
    found: dict[UUID, Activity] = {}
    for entry in session.scalars(
        select(Activity)
        .where(Activity.alert_id.in_(alert_ids), Activity.source == "discord")
        .order_by(Activity.at.desc(), Activity.created_at.desc())
    ):
        if entry.alert_id is not None and entry.alert_id not in found:
            found[entry.alert_id] = entry
    return found


def change_words(entry: Activity, now: datetime) -> str:
    """What a change did, as a short phrase with no closing period."""
    after = entry.after or {}
    if entry.undoes_id is not None:
        return "Undone"
    if entry.kind == "alert_false_alarm":
        return "Marked as a false alarm"
    if entry.kind == "device_kept":
        watched = "watched" if after.get("watched") else "not watched"
        return f"Kept as {after.get('name')}, {watched}"
    if entry.kind == "device_not_recognized":
        return "Marked Not recognized"
    if entry.kind in ("device_muted", "dns_muted"):
        until = after.get("muted_until")
        if isinstance(until, str):
            return f"Muted until {clock_on(datetime.fromisoformat(until), now)}"
        return "Unmuted"
    return entry.detail.rstrip(".")


def offers_undo(entry: Activity, state: UndoState | None) -> bool:
    """Undo is offered on a change, not on an Undo, while it is available. A mute is taken
    back with Unmute instead (R28)."""
    return (
        state is not None
        and state.available
        and entry.undoes_id is None
        and entry.kind != "device_muted"
    )


def alert_actions(
    session: Session,
    alert: Alert,
    device: Device,
    account: str | None,
    now: datetime,
    *,
    outage_over: bool = False,
) -> Actions:
    """The buttons and lines of `alert`'s message about `device`, as both are now."""
    handled = latest_discord_changes(session, [alert.id]).get(alert.id)
    state = undo_states(session, [handled]).get(handled.id) if handled is not None else None
    by = f" by {account}" if account else ""
    buttons: list[Button] = []
    lines: list[str] = []
    title: str | None = None
    muted = device.muted_until is not None and device.muted_until > now
    mute_from_here = (
        handled is not None
        and handled.kind == "device_muted"
        and handled.undoes_id is None
        and muted
    )
    if alert.kind in ("down", "repeated"):
        if not outage_over:
            if muted and device.muted_until is not None:
                buttons.append(Button("Unmute", custom_id("unmute", alert.id)))
                lines.append(
                    f"Muted until {clock_on(device.muted_until, now)}"
                    f"{by if mute_from_here else ''}. No message will be posted when it comes "
                    "back. This message will still update."
                )
            else:
                buttons.append(Button("Mute 1 hour", custom_id("mute", alert.id)))
        if alert.false_alarm_at is None:
            buttons.append(Button("False alarm", custom_id("false_alarm", alert.id)))
    elif alert.kind in ("new_device", "rejoin"):
        if device.review_state == "kept":
            watched = "Watched" if device.watched else "Not watched"
            title = f"Kept as {device.name}. {watched}."
        elif alert.kind == "new_device" and device.review_state == "new":
            buttons.append(Button("Name and keep", custom_id("keep", alert.id), primary=True))
            buttons.append(Button("Not recognized", custom_id("not_recognized", alert.id)))
            lines.append(REVIEW_POINTER)
        else:
            buttons.append(Button("Name and keep", custom_id("keep", alert.id), primary=True))
    if handled is not None:
        if not mute_from_here:
            lines.append(
                f"{change_words(handled, now)}. Changed{by} from Discord at "
                f"{clock_on(handled.at, now)}."
            )
        if offers_undo(handled, state):
            buttons.append(Button("Undo", custom_id("undo", alert.id, handled.id)))
        elif (
            state is not None
            and not state.available
            and state.reason
            and handled.undoes_id is None
            and handled.kind != "device_muted"
            and state.reason != "Undone."
        ):
            lines.append(state.reason)
    return Actions(buttons=buttons, lines=lines, title=title)


def dns_actions(
    session: Session, alert: Alert, account: str | None, now: datetime, *, over: bool = False
) -> Actions:
    """The buttons and lines of an alert about the DNS check (PRD-0003 R26): those of a Down
    alert. The alert that it works again has none, as an Up alert has none."""
    if alert.kind == "dns_working":
        return Actions()
    handled = latest_discord_changes(session, [alert.id]).get(alert.id)
    by = f" by {account}" if account else ""
    buttons: list[Button] = []
    lines: list[str] = []
    until = dns_state(session).muted_until
    muted = until is not None and until > now
    from_here = handled is not None and handled.kind == "dns_muted" and muted
    if not over:
        if muted and until is not None:
            buttons.append(Button("Unmute", custom_id("unmute", alert.id)))
            lines.append(
                f"Muted until {clock_on(until, now)}{by if from_here else ''}. No message will be "
                "posted when DNS works again. This message will still update."
            )
        else:
            buttons.append(Button("Mute 1 hour", custom_id("mute", alert.id)))
    if alert.false_alarm_at is None:
        buttons.append(Button("False alarm", custom_id("false_alarm", alert.id)))
    if handled is not None and not from_here:
        lines.append(
            f"{change_words(handled, now)}. Changed{by} from Discord at "
            f"{clock_on(handled.at, now)}."
        )
    return Actions(buttons=buttons, lines=lines)
