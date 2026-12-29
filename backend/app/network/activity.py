"""Activity (R56–R59): every entry newest first, filtered by kind and device, with what
happened to its alert, and marking an alert a false alarm."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from app.chat.models import ChatMessage
from app.discord.outcomes import (
    DiscordOutcome,
    SummaryOutcome,
    discord_outcomes,
    summary_outcomes,
)
from app.network.checks import display_name
from app.network.devices import Source, get_device, record_change
from app.network.integrations import dns_config
from app.network.models import Activity, Alert, Device
from app.network.undo import UndoState, undo_states
from app.network.words import clock_on

type ActivityFilter = Literal["all", "state", "new", "changes", "monitor", "discord", "dns"]

PAGE_MAX = 200

_FILTERS: dict[str, ColumnElement[bool]] = {
    # Down and up: every state change.
    "state": Activity.kind == "state_changed",
    "new": Activity.kind.in_(("device_new", "device_rejoined")),
    # Changes Chris made, from the web, chat or Discord (R57, PRD-0002 R52).
    "changes": Activity.source.in_(("web", "chat", "discord")),
    "monitor": Activity.kind.in_(("no_data", "ip_changed")),
    # Daily summaries, times Discord could not be reached, and changes made from Discord
    # (PRD-0002 R54).
    "discord": or_(
        Activity.kind.in_(("daily_summary", "discord_unreachable")),
        Activity.source == "discord",
    ),
    # Changes of DNS state, and muting its alerts (PRD-0003 R28).
    "dns": Activity.kind.in_(("dns_changed", "dns_muted")),
}


class AlertNotFound(Exception):
    pass


class AlertNotSent(Exception):
    """Only an alert that was sent can be a false alarm."""


class AlertRead(BaseModel):
    id: UUID
    kind: str
    text: str
    # When the change it is about happened: counted as down, came back, joined.
    changed_at: datetime
    sent_at: datetime | None
    # Seconds from the change to the alert being sent (R58).
    delay_seconds: int | None
    reason_not_sent: str | None
    channel_posted_at: datetime | None
    channel_note: str | None
    combined_count: int | None
    false_alarm_at: datetime | None
    # What happened to it in Discord (PRD-0002 R53); null when nothing was queued for it.
    discord: DiscordOutcome | None = None


class ActivityEntry(BaseModel):
    id: UUID
    at: datetime
    kind: str
    device_id: UUID | None
    device_name: str | None
    detail: str
    source: str
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    alert: AlertRead | None
    # When the restart summary about this No data period went to chat (R21).
    summary_at: datetime | None
    # Why no alert was considered, for entries that never raise one.
    no_alert: str | None
    # For a change Chris made: whether Undo is offered, or why not (R65). Null otherwise.
    undo: UndoState | None
    # For a daily summary: what became of it in Discord (PRD-0002 R54, R58). Null otherwise.
    daily_summary: SummaryOutcome | None = None


class ActivityPage(BaseModel):
    entries: list[ActivityEntry]
    # Entries matching the filters, across all pages.
    total: int
    has_more: bool
    # Whether to offer the DNS filter: only while the DNS check is on (PRD-0003 R2).
    dns: bool = False


def alert_read(alert: Alert, discord: DiscordOutcome | None = None) -> AlertRead:
    delay = (
        max(0, round((alert.sent_at - alert.changed_at).total_seconds()))
        if alert.sent_at is not None
        else None
    )
    return AlertRead(
        id=alert.id,
        kind=alert.kind,
        text=alert.text,
        changed_at=alert.changed_at,
        sent_at=alert.sent_at,
        delay_seconds=delay,
        reason_not_sent=alert.reason_not_sent,
        channel_posted_at=alert.channel_posted_at,
        channel_note=alert.channel_note,
        combined_count=alert.combined_count,
        false_alarm_at=alert.false_alarm_at,
        discord=discord,
    )


def _no_alert(entry: Activity) -> str:
    if entry.kind == "state_changed" and (entry.after or {}).get("state") in ("online", "away"):
        return "No alert. Not watched."
    return "No alert"


def list_activity(
    session: Session,
    activity_filter: ActivityFilter = "all",
    device_id: UUID | None = None,
    limit: int = 50,
    offset: int = 0,
) -> ActivityPage:
    conditions: list[ColumnElement[bool]] = []
    if activity_filter != "all":
        conditions.append(_FILTERS[activity_filter])
    if device_id is not None:
        get_device(session, device_id)
        conditions.append(Activity.device_id == device_id)
    total = session.scalar(select(func.count()).select_from(Activity).where(*conditions)) or 0
    rows = session.execute(
        select(Activity, Device.name)
        .outerjoin(Device, Device.id == Activity.device_id)
        .where(*conditions)
        .order_by(Activity.at.desc(), Activity.created_at.desc(), Activity.id)
        .limit(limit)
        .offset(offset)
    ).all()
    ids = [entry.id for entry, _ in rows]
    alerts = {
        a.activity_id: a for a in session.scalars(select(Alert).where(Alert.activity_id.in_(ids)))
    }
    discord = discord_outcomes(session, (a.id for a in alerts.values()))
    summaries: dict[UUID | None, datetime] = {
        activity_id: at
        for activity_id, at in session.execute(
            select(ChatMessage.activity_id, func.min(ChatMessage.at))
            .where(ChatMessage.activity_id.in_(ids), ChatMessage.kind == "summary")
            .group_by(ChatMessage.activity_id)
        )
    }
    undo = undo_states(session, [entry for entry, _ in rows])
    daily = summary_outcomes(session, (e.id for e, _ in rows if e.kind == "daily_summary"))
    entries = []
    for entry, name in rows:
        alert = alerts.get(entry.id)
        summary_at = summaries.get(entry.id)
        entries.append(
            ActivityEntry(
                id=entry.id,
                at=entry.at,
                kind=entry.kind,
                device_id=entry.device_id,
                device_name=name,
                detail=entry.detail,
                source=entry.source,
                before=entry.before,
                after=entry.after,
                alert=alert_read(alert, discord.get(alert.id)) if alert is not None else None,
                summary_at=summary_at,
                no_alert=None if alert is not None or summary_at is not None else _no_alert(entry),
                undo=undo.get(entry.id),
                daily_summary=daily.get(entry.id),
            )
        )
    return ActivityPage(
        entries=entries,
        total=total,
        has_more=offset + len(entries) < total,
        dns=dns_config(session) is not None,
    )


def mark_false_alarm(session: Session, alert_id: UUID, now: datetime, source: Source) -> AlertRead:
    """Mark a sent alert a false alarm (R59, PRD-0002 R55). Marking it again keeps the first
    time.

    Whatever the source, marking writes an `alert_false_alarm` entry that Undo can take back
    (PLAN-0002 Q5): it lists `false_alarm_at` before and after, and names the alert."""
    alert = session.get(Alert, alert_id)
    if alert is None:
        raise AlertNotFound
    if alert.sent_at is None:
        raise AlertNotSent
    if alert.false_alarm_at is None:
        alert.false_alarm_at = now
        entry = session.get(Activity, alert.activity_id) if alert.activity_id else None
        device = session.get(Device, entry.device_id) if entry and entry.device_id else None
        about = "DNS " if entry is not None and entry.kind == "dns_changed" else ""
        what = f"the {clock_on(alert.sent_at, now)} {about}alert"
        record_change(
            session,
            device,
            "alert_false_alarm",
            (
                f"{display_name(device)}: marked {what} a false alarm."
                if device is not None
                else f"Marked {what} a false alarm."
            ),
            {"false_alarm_at": None},
            {"false_alarm_at": now.isoformat()},
            now,
            source,
            alert.id,
        )
    return alert_read(alert, discord_outcomes(session, [alert.id]).get(alert.id))
