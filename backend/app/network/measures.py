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


class Measures(BaseModel):
    window_days: int
    since: datetime
    down_alert: AlertTiming
    new_device_alert: AlertTiming
    false_alarms: int
    alerts_sent: int
    no_data: NoDataTotal
    review: ReviewBacklog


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
    )
