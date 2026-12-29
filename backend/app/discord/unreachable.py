"""When Outpost cannot reach Discord (R47 to R50, R57).

Unreachable means a connection error, a timeout or a 5xx (`DiscordUnreachable`). The first
such answer opens a period (`start`). While it is open, every message queued or waiting is
held: alerts still reach chat and ntfy, which never wait on Discord. Each pass of the
`discord` service then probes Discord (`check`); the first answer closes the period
(`recover`), which:

1. writes the `discord_unreachable` Activity entry;
2. queues one catch-up message listing each held message with the time it happened (R48).
   It mentions the linked account when one of its alerts is of a kind "Mention me for" has
   on, and during quiet hours is posted without a notification and without a mention (R57);
3. queues, after it, an outage message for each device whose held Down alert is about an
   outage still going (R49). The catch-up already notified, so these do not mention;
4. queues, last, a daily summary that was held, marked late (R58). It is not listed in the
   catch-up: it appeared in chat in Outpost on time and is posted whole.

A 429 is not unreachable: the service waits the time Discord asks for (`app.discord.bot`).
"""

import logging
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.discord.client import DiscordClient, DiscordError, DiscordRateLimited, DiscordUnreachable
from app.discord.models import CHAT_KINDS, DiscordMessage, DiscordUnreachablePeriod
from app.discord.outbox import NOT_CONNECTED, connected, mentions, open_period, settle_summary
from app.network.dns_state import failure_of
from app.network.models import Activity, Alert, Device, StatePeriod
from app.network.settings import read_settings
from app.network.words import clock, in_quiet_hours, length

log = logging.getLogger(__name__)


def unreachable_since(session: Session) -> datetime | None:
    """Since when Discord has not been reachable; None while it is, or is not connected."""
    period = open_period(session)
    if period is None or connected(session) is None:
        return None
    return period.started_at


def _hold_pending(session: Session, period: DiscordUnreachablePeriod) -> None:
    # A catch-up not yet posted stays pending: it reports its own period, and is posted
    # before the next one. A chat answer stays pending too: it is posted once Discord
    # answers, not listed in the catch-up.
    session.execute(
        update(DiscordMessage)
        .where(
            DiscordMessage.status == "pending",
            DiscordMessage.kind.not_in(("catch_up", *CHAT_KINDS)),
        )
        .values(status="held", unreachable_period_id=period.id)
    )
    session.flush()


def start(session: Session, now: datetime) -> DiscordUnreachablePeriod:
    """Discord did not answer: open a period, unless one is open, and hold what waits."""
    period = open_period(session)
    if period is None:
        period = DiscordUnreachablePeriod(started_at=now)
        session.add(period)
        session.flush()
        log.warning("Discord could not be reached; holding messages until it can")
    _hold_pending(session, period)
    return period


def _held(session: Session, period: DiscordUnreachablePeriod) -> list[DiscordMessage]:
    return list(
        session.scalars(
            select(DiscordMessage)
            .where(
                DiscordMessage.status == "held",
                DiscordMessage.unreachable_period_id == period.id,
            )
            .order_by(DiscordMessage.id)
        )
    )


def _were_held(count: int) -> str:
    if count == 0:
        return "No alert was held."
    if count == 1:
        return "1 alert was held. It appeared in chat here on time."
    every = "Both" if count == 2 else "All"
    return f"{count} alerts were held. {every} appeared in chat here on time."


def _still_down(session: Session, alert: Alert) -> bool:
    """Whether a Down alert's outage is still going."""
    entry = session.get(Activity, alert.activity_id) if alert.activity_id else None
    if entry is None or entry.device_id is None:
        return False
    device = session.get(Device, entry.device_id)
    if device is None or device.state != "down":
        return False
    since = (entry.after or {}).get("since")
    if not isinstance(since, str):
        return False
    outage = session.scalar(
        select(StatePeriod).where(
            StatePeriod.device_id == device.id,
            StatePeriod.state == "down",
            StatePeriod.started_at == datetime.fromisoformat(since),
        )
    )
    return outage is not None and outage.ended_at is None


def _dns_still_failing(session: Session, alert: Alert) -> bool:
    entry = session.get(Activity, alert.activity_id) if alert.activity_id else None
    failure = failure_of(session, entry) if entry is not None else None
    return failure is not None and failure.ended_at is None


def recover(session: Session, period: DiscordUnreachablePeriod, now: datetime) -> None:
    """Discord answers again: close the period, record it, and queue the catch-up and the
    outage messages of devices still down."""
    period.ended_at = now
    held = _held(session, period)
    settings = read_settings(session).values
    alerts = [
        (row, alert)
        for row in held
        if row.kind == "alert" and (alert := session.get(Alert, row.alert_id)) is not None
    ]
    listed = [row for row in held if row.kind in ("alert", "restart_summary", "no_data")]
    session.add(
        Activity(
            at=period.started_at,
            kind="discord_unreachable",
            detail=(
                f"Discord could not be reached for {length(now - period.started_at)}, until "
                f"{clock(now)}. {_were_held(len(alerts))}"
            ),
            source="monitor",
        )
    )
    quiet = in_quiet_hours(settings.quiet_hours, now)
    if listed:
        catch_up = DiscordMessage(
            kind="catch_up",
            status="pending",
            unreachable_period_id=period.id,
            silent=quiet,
            mentioned=not quiet and any(mentions(settings, a.kind) for _, a in alerts),
            queued_at=now,
        )
        session.add(catch_up)
        session.flush()
        for row in listed:
            row.summary_id = catch_up.id
    for row in held:
        row.status = "caught_up"
    for _, alert in alerts:
        if (alert.kind == "down" and _still_down(session, alert)) or (
            alert.kind == "dns_failing" and _dns_still_failing(session, alert)
        ):
            session.add(
                DiscordMessage(
                    kind="alert",
                    alert_id=alert.id,
                    status="pending",
                    silent=quiet,
                    mentioned=False,
                    queued_at=now,
                )
            )
    for row in held:
        if row.kind == "daily_summary":
            # R58: posted once, after the catch-up, marked with the time it was due; the
            # period on the row is what marks it late.
            session.add(
                DiscordMessage(
                    kind="daily_summary",
                    daily_summary_id=row.daily_summary_id,
                    status="pending",
                    unreachable_period_id=period.id,
                    silent=quiet,
                    mentioned=row.mentioned and not quiet,
                    queued_at=now,
                )
            )
    session.flush()
    log.info("Discord can be reached again; %d held messages caught up", len(held))


def _close_disconnected(session: Session, period: DiscordUnreachablePeriod, now: datetime) -> None:
    """Disconnected while unreachable: nothing will be posted, so nothing is caught up."""
    period.ended_at = now
    for row in _held(session, period):
        row.status, row.note = "skipped", NOT_CONNECTED
        settle_summary(session, row)
    session.flush()


def check(session: Session, client: DiscordClient, now: datetime) -> bool:
    """Whether Discord can be posted to now. While a period is open, hold what waits and
    probe Discord; the first answer ends the period (`recover`)."""
    period = open_period(session)
    if period is None:
        return True
    connection = connected(session)
    if connection is None:
        _close_disconnected(session, period, now)
        return True
    _hold_pending(session, period)
    try:
        client.servers(connection.bot_token)
    except DiscordUnreachable, DiscordRateLimited:
        return False
    except DiscordError:
        # Discord answered, if only to refuse; posting records the reason (401, 403, 404).
        pass
    recover(session, period, now)
    return True
