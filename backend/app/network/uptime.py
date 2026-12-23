"""Uptime, outages and the 7-day timeline for one device (R16, R17, R18, R20).

Only Up and Down time counts toward uptime. No data time is cut out of both and reported on
its own (D8); Online and Away, the states of a device that is not watched, count toward
nothing. Every function takes `now`, so tests never read the clock.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.network.models import NoDataPeriod, StatePeriod

type Interval = tuple[datetime, datetime]

WINDOWS: dict[str, timedelta] = {
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}
LONGEST = max(WINDOWS.values())
TIMELINE = WINDOWS["7d"]


@dataclass(frozen=True)
class Period:
    state: str
    start: datetime
    end: datetime | None  # None while open


@dataclass(frozen=True)
class Uptime:
    window: str
    # None when the window holds no Up or Down time at all.
    percent: float | None
    minutes_down: int
    outages: int
    minutes_no_data: int


@dataclass(frozen=True)
class Segment:
    state: str  # up, down, online, away or no_data
    start: datetime
    end: datetime


@dataclass(frozen=True)
class Outage:
    started_at: datetime
    ended_at: datetime | None
    minutes: int


def merge(intervals: Iterable[Interval]) -> list[Interval]:
    """The union of `intervals`, sorted, with overlapping and touching ones joined."""
    merged: list[Interval] = []
    for start, end in sorted(i for i in intervals if i[1] > i[0]):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _clip(start: datetime, end: datetime | None, lo: datetime, hi: datetime) -> Interval | None:
    s, e = max(start, lo), min(end or hi, hi)
    return (s, e) if e > s else None


def _split(span: Interval, no_data: Sequence[Interval]) -> list[tuple[bool, Interval]]:
    """`span` cut into pieces, each marked True where it lies inside No data."""
    pieces: list[tuple[bool, Interval]] = []
    cursor, end = span
    for nd_start, nd_end in no_data:
        if nd_end <= cursor or nd_start >= end:
            continue
        if nd_start > cursor:
            pieces.append((False, (cursor, nd_start)))
        cut = min(nd_end, end)
        pieces.append((True, (max(nd_start, cursor), cut)))
        cursor = cut
    if cursor < end:
        pieces.append((False, (cursor, end)))
    return pieces


def _seconds(interval: Interval) -> float:
    return (interval[1] - interval[0]).total_seconds()


def _minutes(seconds: float) -> int:
    return round(seconds / 60)


def uptime(
    periods: Sequence[Period], no_data: Sequence[Interval], now: datetime, window: str
) -> Uptime:
    """Uptime over the `window` ending `now`. `no_data` must already be merged."""
    lo = now - WINDOWS[window]
    up = down = missing = 0.0
    outages = 0
    for period in periods:
        if period.state not in ("up", "down"):
            continue
        span = _clip(period.start, period.end, lo, now)
        if span is None:
            continue
        if period.state == "down":
            outages += 1
        for is_no_data, piece in _split(span, no_data):
            if is_no_data:
                missing += _seconds(piece)
            elif period.state == "up":
                up += _seconds(piece)
            else:
                down += _seconds(piece)
    known = up + down
    return Uptime(
        window=window,
        percent=round(100 * up / known, 2) if known > 0 else None,
        minutes_down=_minutes(down),
        outages=outages,
        minutes_no_data=_minutes(missing),
    )


def timeline(
    periods: Sequence[Period], no_data: Sequence[Interval], now: datetime
) -> list[Segment]:
    """The last 7 days as consecutive segments; No data replaces whatever state it covers."""
    lo = now - TIMELINE
    segments: list[Segment] = []
    for period in sorted(periods, key=lambda p: p.start):
        span = _clip(period.start, period.end, lo, now)
        if span is None:
            continue
        for is_no_data, (start, end) in _split(span, no_data):
            state = "no_data" if is_no_data else period.state
            last = segments[-1] if segments else None
            if last is not None and last.state == state and last.end == start:
                segments[-1] = Segment(state, last.start, end)
            else:
                segments.append(Segment(state, start, end))
    return segments


def outages(periods: Sequence[Period], now: datetime) -> list[Outage]:
    """Down periods that overlap the last 30 days, newest first."""
    lo = now - LONGEST
    found = [
        Outage(p.start, p.end, _minutes(((p.end or now) - p.start).total_seconds()))
        for p in periods
        if p.state == "down" and (p.end is None or p.end > lo)
    ]
    return sorted(found, key=lambda o: o.started_at, reverse=True)


# --- Loading ---------------------------------------------------------------------------------


def load_no_data(session: Session, now: datetime, span: timedelta = LONGEST) -> list[Interval]:
    """No data periods overlapping the `span` before `now`, merged; an open one runs to `now`."""
    lo = now - span
    rows = session.scalars(
        select(NoDataPeriod).where(
            NoDataPeriod.started_at < now,
            or_(NoDataPeriod.ended_at.is_(None), NoDataPeriod.ended_at > lo),
        )
    )
    return merge((r.started_at, r.ended_at or now) for r in rows)


def load_periods(
    session: Session, device_ids: Iterable[UUID], now: datetime, span: timedelta = LONGEST
) -> dict[UUID, list[Period]]:
    """Each device's state periods that overlap the `span` before `now`."""
    ids = list(device_ids)
    found: dict[UUID, list[Period]] = {device_id: [] for device_id in ids}
    if not ids:
        return found
    lo = now - span
    rows = session.scalars(
        select(StatePeriod)
        .where(
            StatePeriod.device_id.in_(ids),
            StatePeriod.started_at <= now,
            or_(StatePeriod.ended_at.is_(None), StatePeriod.ended_at > lo),
        )
        .order_by(StatePeriod.started_at)
    )
    for row in rows:
        found[row.device_id].append(Period(row.state, row.started_at, row.ended_at))
    return found
