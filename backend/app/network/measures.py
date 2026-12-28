"""The five figures on Settings for the last 30 days (R60, PRD Success metrics).

- Time to a Down alert: from the outage start (R11) to the alert going to chat, as the middle
  value over Down and combined alerts sent in the window.
- Time to a new-device alert: from the device being first seen to the alert going to chat.
- False alarms out of alerts sent. Test alerts (R55) are not counted anywhere.
- Minutes of No data: the part of every No data period inside the window, open ones to now.
- New devices waiting for review. Not recognized devices have been reviewed and are left out.
"""

from datetime import datetime, timedelta
from statistics import median

from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.discord.models import DiscordConnection, DiscordMessage, DiscordUnreachablePeriod
from app.network.models import Activity, Alert, Device, NoDataPeriod

WINDOW_DAYS = 30


class AlertTiming(BaseModel):
    # The middle value in seconds; null when no such alert was sent in the window.
    median_seconds: int | None
    alerts: int


class NoDataTotal(BaseModel):
    minutes: int
    periods: int


class ReviewBacklog(BaseModel):
    # New devices only (Q19).
    waiting: int
    oldest_since: datetime | None


class LongestUnreachable(BaseModel):
    # The part inside the window; an open period runs to now.
    seconds: int
    started_at: datetime
    ended_at: datetime | None


class DiscordMeasures(BaseModel):
    """PRD-0002 R56, for the last 30 days or since Discord was connected if that is shorter."""

    since: datetime
    # Alerts posted to the channel, and the middle time from sent to posted.
    alerts_posted: AlertTiming
    # Alerts held because Discord could not be reached, and the catch-ups that listed them.
    alerts_held: int
    catch_ups: int
    # Null when Discord was reachable the whole time.
    longest_unreachable: LongestUnreachable | None
    # Posted alerts followed by a button press or a chat change in Discord.
    alerts_handled: int


class Measures(BaseModel):
    window_days: int
    since: datetime
    down_alert: AlertTiming
    new_device_alert: AlertTiming
    false_alarms: int
    alerts_sent: int
    no_data: NoDataTotal
    review: ReviewBacklog
    # Null while Discord is not connected.
    discord: DiscordMeasures | None = None


def _timing(spans: list[timedelta]) -> AlertTiming:
    if not spans:
        return AlertTiming(median_seconds=None, alerts=0)
    seconds = median(max(0.0, span.total_seconds()) for span in spans)
    return AlertTiming(median_seconds=round(seconds), alerts=len(spans))


def _outage_start(entry: Activity) -> datetime | None:
    since = (entry.after or {}).get("since")
    return datetime.fromisoformat(since) if isinstance(since, str) else None


def read_measures(session: Session, now: datetime) -> Measures:
    since = now - timedelta(days=WINDOW_DAYS)
    sent = (Alert.sent_at.is_not(None), Alert.sent_at > since, Alert.kind != "test")

    down_spans: list[timedelta] = []
    for alert, entry in session.execute(
        select(Alert, Activity)
        .join(Activity, Activity.id == Alert.activity_id)
        .where(*sent, Alert.kind.in_(("down", "repeated")))
    ):
        start = _outage_start(entry)
        if alert.sent_at is not None and start is not None:
            down_spans.append(alert.sent_at - start)

    new_spans = [
        sent_at - first_seen
        for sent_at, first_seen in session.execute(
            select(Alert.sent_at, Device.first_seen_at)
            .join(Activity, Activity.id == Alert.activity_id)
            .join(Device, Device.id == Activity.device_id)
            .where(*sent, Alert.kind == "new_device")
        )
        if sent_at is not None
    ]

    alerts_sent, false_alarms = session.execute(
        select(func.count(), func.count(Alert.false_alarm_at)).select_from(Alert).where(*sent)
    ).one()

    no_data = session.scalars(
        select(NoDataPeriod).where(
            NoDataPeriod.started_at < now,
            or_(NoDataPeriod.ended_at.is_(None), NoDataPeriod.ended_at > since),
        )
    ).all()
    no_data_seconds = sum(
        max(0.0, (min(p.ended_at or now, now) - max(p.started_at, since)).total_seconds())
        for p in no_data
    )

    waiting, oldest = session.execute(
        select(func.count(), func.min(Device.first_seen_at)).where(Device.review_state == "new")
    ).one()

    return Measures(
        window_days=WINDOW_DAYS,
        since=since,
        down_alert=_timing(down_spans),
        new_device_alert=_timing(new_spans),
        false_alarms=false_alarms,
        alerts_sent=alerts_sent,
        no_data=NoDataTotal(minutes=round(no_data_seconds / 60), periods=len(no_data)),
        review=ReviewBacklog(waiting=waiting, oldest_since=oldest),
        discord=read_discord_measures(session, now),
    )


def read_discord_measures(session: Session, now: datetime) -> DiscordMeasures | None:
    """The four Discord figures (PRD-0002 R56); None while Discord is not connected.

    - Alerts posted: each alert counts once, at the first time a message for it was posted;
      the time is from the alert going to chat to that post. A held alert is counted as held
      instead, even when a device still down got its own outage message after the catch-up.
    - Held: alerts queued while Discord could not be reached, and the catch-ups listing them.
    - Longest time unreachable: the longest period's part inside the window.
    - Handled: posted alerts followed by a change from Discord: one made with the alert's
      buttons, or a change to the same device from the channel after the alert was posted and
      before the next alert about that device was posted.
    """
    connection = session.scalar(select(DiscordConnection))
    if connection is None or connection.connected_at is None:
        return None
    since = max(now - timedelta(days=WINDOW_DAYS), connection.connected_at)

    first_posted = (
        select(DiscordMessage.alert_id, func.min(DiscordMessage.posted_at).label("posted_at"))
        .where(DiscordMessage.kind == "alert", DiscordMessage.status == "posted")
        .group_by(DiscordMessage.alert_id)
        .subquery()
    )
    posted = session.execute(
        select(Alert.id, Alert.sent_at, first_posted.c.posted_at, Activity.device_id)
        .join(first_posted, first_posted.c.alert_id == Alert.id)
        .outerjoin(Activity, Activity.id == Alert.activity_id)
        .where(
            Alert.kind != "test",
            Alert.id.not_in(
                select(DiscordMessage.alert_id).where(
                    DiscordMessage.kind == "alert",
                    DiscordMessage.unreachable_period_id.is_not(None),
                )
            ),
            first_posted.c.posted_at > since,
            first_posted.c.posted_at <= now,
        )
        .order_by(first_posted.c.posted_at)
    ).all()
    spans = [p.posted_at - p.sent_at for p in posted if p.sent_at is not None]

    alerts_held = (
        session.scalar(
            select(func.count(func.distinct(DiscordMessage.alert_id))).where(
                DiscordMessage.kind == "alert",
                DiscordMessage.unreachable_period_id.is_not(None),
                DiscordMessage.queued_at > since,
            )
        )
        or 0
    )
    catch_ups = (
        session.scalar(
            select(func.count())
            .select_from(DiscordMessage)
            .where(DiscordMessage.kind == "catch_up", DiscordMessage.queued_at > since)
        )
        or 0
    )

    longest: LongestUnreachable | None = None
    for period in session.scalars(
        select(DiscordUnreachablePeriod).where(
            DiscordUnreachablePeriod.started_at < now,
            or_(
                DiscordUnreachablePeriod.ended_at.is_(None),
                DiscordUnreachablePeriod.ended_at > since,
            ),
        )
    ):
        seconds = round(
            (min(period.ended_at or now, now) - max(period.started_at, since)).total_seconds()
        )
        if longest is None or seconds > longest.seconds:
            longest = LongestUnreachable(
                seconds=max(0, seconds), started_at=period.started_at, ended_at=period.ended_at
            )

    changes = session.execute(
        select(Activity.alert_id, Activity.device_id, Activity.at).where(
            Activity.source == "discord", Activity.at > since, Activity.undoes_id.is_(None)
        )
    ).all()
    by_alert = {c.alert_id for c in changes if c.alert_id is not None}
    handled = 0
    for index, alert in enumerate(posted):
        if alert.id in by_alert:
            handled += 1
            continue
        if alert.device_id is None:
            continue
        until = next(
            (p.posted_at for p in posted[index + 1 :] if p.device_id == alert.device_id), None
        )
        if any(
            c.device_id == alert.device_id
            and c.at >= alert.posted_at
            and (until is None or c.at < until)
            for c in changes
        ):
            handled += 1

    return DiscordMeasures(
        since=since,
        alerts_posted=_timing(spans),
        alerts_held=alerts_held,
        catch_ups=catch_ups,
        longest_unreachable=longest,
        alerts_handled=handled,
    )
