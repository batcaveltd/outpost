"""The daily summary (R42 to R46, R58): one message each day about the day before.

The monitor calls `write_due_summary` on every pass. Once the time in Settings has passed in
the home's time zone (`TZ`) and no summary exists for the day before, it writes one, with
three records in the pass's transaction:

- the chat message in Outpost (kind `daily_summary`), on time whatever Discord does (R45);
- the outbox row for the channel, held like an alert while Discord cannot be reached;
- the `daily_summary` Activity entry (R54), whose Discord outcome is the summary's status.

While the summary is off or Discord is not connected it writes nothing anywhere (PLAN-0002
Q6). A summary still held when the next one is written is skipped and recorded as not posted
(R58). A held one that Discord takes again is posted after the catch-up, marked with the time
it was due (`app.discord.unreachable.recover`), and recorded as posted late.

The day covers midnight to midnight in `TZ`. It states how many watched devices are up now,
each outage that overlaps the day with its start, end and length, the devices that joined,
the New devices waiting for review and the oldest one's wait, and the No data time in the
day (R43). A day with no outage, no new device and no No data time is one line (R44).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.chat.models import ChatMessage
from app.config import get_settings
from app.discord.models import DailySummary, DiscordMessage
from app.discord.outbox import connected, open_period
from app.network.dns_state import STATE_TITLES, failures_in
from app.network.models import Activity, Address, Device, NoDataPeriod, StatePeriod
from app.network.settings import read_settings
from app.network.uptime import merge
from app.network.words import clock, in_quiet_hours, length, local

SKIPPED = "Not posted: Discord could still not be reached when the next summary was due."


@dataclass(frozen=True)
class Built:
    """What a summary says: the Discord embed's title and its one line or fields, and the
    text chat in Outpost shows."""

    title: str
    body: str | None
    fields: Sequence[tuple[str, str]]
    text: str
    waiting: int


def _zone() -> ZoneInfo:
    return ZoneInfo(get_settings().tz)


def due(now: datetime, at: time) -> tuple[date, datetime]:
    """The day the summary due today covers, and when it is due: `at` today in `TZ`."""
    today = local(now).date()
    return today - timedelta(days=1), datetime.combine(today, at.replace(tzinfo=None), _zone())


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """Midnight to midnight in `TZ`; a day with a clock change is 23 or 25 hours long."""
    zone = _zone()
    return (
        datetime.combine(day, time(0), zone),
        datetime.combine(day + timedelta(days=1), time(0), zone),
    )


def day_words(day: date) -> str:
    """Tuesday December 22."""
    return f"{day.strftime('%A %B')} {day.day}"


def _plural(count: int, word: str) -> str:
    return f"{count} {word}{'' if count == 1 else 's'}"


def _at(at: datetime, day: date) -> str:
    """6:49 PM on the summarized day; Dec 21, 11:40 PM on another."""
    if local(at).date() == day:
        return clock(at)
    return f"{local(at).strftime('%b')} {local(at).day}, {clock(at)}"


def _waited(span: timedelta) -> str:
    if span >= timedelta(days=1):
        return _plural(span.days, "day")
    return length(span)


def _name(device: Device, maker: str | None) -> str:
    if device.name:
        return device.name
    return f"an unnamed {maker} device" if maker else "an unnamed device"


def build(session: Session, day: date, now: datetime) -> Built:
    """The summary of `day`, from the records as they are at `now` (R43, R44)."""
    start, end = day_bounds(day)
    title = f"Yesterday, {day_words(day)}"

    watched, up = session.execute(
        select(func.count(), func.count().filter(Device.state == "up")).where(
            Device.watched.is_(True)
        )
    ).one()
    verb = "is" if up == 1 else "are"
    up_field = f"{up} of {watched} {verb} up now." if watched else "No devices are watched."
    up_sentence = (
        f"{up} of {watched} watched {'device' if watched == 1 else 'devices'} {verb} up now."
        if watched
        else "No devices are watched."
    )

    outages = session.execute(
        select(StatePeriod, Device)
        .join(Device, Device.id == StatePeriod.device_id)
        .where(
            StatePeriod.state == "down",
            StatePeriod.started_at < end,
            or_(StatePeriod.ended_at.is_(None), StatePeriod.ended_at > start),
        )
        .order_by(StatePeriod.started_at)
    ).all()
    outage_lines = []
    for period, device in outages:
        name = device.name or "Unnamed device"
        if period.ended_at is None:
            outage_lines.append(f"{name}, from {_at(period.started_at, day)}, still down")
        else:
            outage_lines.append(
                f"{name}, {_at(period.started_at, day)} to {_at(period.ended_at, day)}, "
                f"{length(period.ended_at - period.started_at)}"
            )

    maker_of = (
        select(func.min(Address.maker))
        .where(Address.device_id == Device.id)
        .correlate(Device)
        .scalar_subquery()
    )
    joined = session.execute(
        select(Device, maker_of)
        .where(Device.first_seen_at >= start, Device.first_seen_at < end)
        .order_by(Device.first_seen_at)
    ).all()
    joined_parts = []
    for device, maker in joined:
        name = _name(device, maker)
        if device.review_state == "kept":
            joined_parts.append(f"kept as {name}" if device.name else f"{name}, kept")
        elif device.review_state == "not_recognized":
            joined_parts.append(f"{name}, marked Not recognized")
        else:
            joined_parts.append(f"{name}, waiting for review")

    waiting, oldest = session.execute(
        select(func.count(), func.min(Device.first_seen_at)).where(Device.review_state == "new")
    ).one()
    if waiting and oldest is not None:
        devices = "1 device" if waiting == 1 else f"{waiting} devices"
        it = "It has" if waiting == 1 else "The oldest has"
        waiting_field = f"{devices}. {it} waited {_waited(now - oldest)}."
        waiting_sentence = (
            f"{devices} {'is' if waiting == 1 else 'are'} waiting for review; "
            f"{'it has' if waiting == 1 else 'the oldest has'} waited {_waited(now - oldest)}."
        )
    else:
        waiting_field, waiting_sentence = "None.", ""

    gaps = merge(
        (max(p.started_at, start), min(p.ended_at or now, end))
        for p in session.scalars(
            select(NoDataPeriod).where(
                NoDataPeriod.started_at < end,
                or_(NoDataPeriod.ended_at.is_(None), NoDataPeriod.ended_at > start),
            )
        )
    )
    missing = sum((gap_end - gap_start for gap_start, gap_end in gaps), timedelta())
    if gaps:
        spans = ", ".join(f"{_at(s, day)} to {_at(e, day)}" for s, e in gaps)
        monitor_field = f"No data for {length(missing)}: {spans}."
    else:
        monitor_field = "Ran all day. No gaps."

    # DNS failures (PRD-0003 R29). Nothing is said about DNS on a day without one.
    dns_lines = []
    for failure in failures_in(session, start, end):
        what = STATE_TITLES[failure.state]
        if failure.ended_at is None:
            dns_lines.append(f"{what}, from {_at(failure.started_at, day)}, still failing")
        else:
            dns_lines.append(
                f"{what}, {_at(failure.started_at, day)} to {_at(failure.ended_at, day)}, "
                f"{length(failure.ended_at - failure.started_at)}"
            )

    if not outage_lines and not joined and not gaps and not dns_lines:
        body = f"{up_sentence} No outages, no new devices, no gaps."
        quiet_title = f"{title}: all quiet."
        text = f"{quiet_title} {body}"
        if waiting_sentence:
            text += f" {waiting_sentence[0].upper()}{waiting_sentence[1:]}"
        return Built(title=quiet_title, body=body, fields=(), text=text, waiting=waiting)

    outages_field = "\n".join(outage_lines) if outage_lines else "None."
    joined_field = f"{len(joined)} joined: {'; '.join(joined_parts)}." if joined else "None."
    sentences = [f"{title}.", up_sentence]
    if outage_lines:
        sentences.append(f"{_plural(len(outage_lines), 'outage')}: {'; '.join(outage_lines)}.")
    else:
        sentences.append("No outages.")
    if dns_lines:
        sentences.append(f"{'; '.join(dns_lines)}.")
    if joined:
        sentences.append(f"{_plural(len(joined), 'new device')}: {'; '.join(joined_parts)}.")
    if waiting_sentence:
        sentences.append(waiting_sentence[0].upper() + waiting_sentence[1:])
    if gaps:
        sentences.append(monitor_field)
    return Built(
        title=title,
        body=None,
        fields=(
            ("Watched devices", up_field),
            ("Outages", outages_field),
            *((("DNS", "\n".join(dns_lines)),) if dns_lines else ()),
            ("New devices", joined_field),
            ("Waiting for review", waiting_field),
            ("Monitor", monitor_field),
        ),
        text=" ".join(sentences),
        waiting=waiting,
    )


def _skip_held(session: Session) -> None:
    """A summary still held for Discord when the next one is due is not posted (R58)."""
    for row, summary in session.execute(
        select(DiscordMessage, DailySummary)
        .join(DailySummary, DailySummary.id == DiscordMessage.daily_summary_id)
        .where(DiscordMessage.kind == "daily_summary", DiscordMessage.status == "held")
    ):
        row.status, row.note = "skipped", SKIPPED
        summary.status, summary.note = "skipped", SKIPPED
    session.flush()


def write_due_summary(session: Session, now: datetime) -> DailySummary | None:
    """Write the summary of the day before once it is due, unless one exists for that day.
    Nothing while the summary is off or Discord is not connected (R46, Q6)."""
    settings = read_settings(session).values
    if not settings.daily_summary_enabled or connected(session) is None:
        return None
    day, due_at = due(now, settings.daily_summary_time)
    if now < due_at:
        return None
    if session.scalar(select(DailySummary.id).where(DailySummary.day == day)) is not None:
        return None
    _skip_held(session)
    built = build(session, day, now)
    message = ChatMessage(at=now, author="outpost", kind="daily_summary", text=built.text)
    entry = Activity(
        at=now, kind="daily_summary", detail=f"Summary for {day_words(day)}.", source="monitor"
    )
    session.add_all([message, entry])
    session.flush()
    summary = DailySummary(
        day=day,
        due_at=due_at,
        title=built.title,
        body=built.body,
        fields=[list(field) for field in built.fields],
        text=built.text,
        waiting=built.waiting,
        status="pending",
        chat_message_id=message.id,
        activity_id=entry.id,
    )
    session.add(summary)
    session.flush()
    quiet = in_quiet_hours(settings.quiet_hours, now)
    period = open_period(session)
    session.add(
        DiscordMessage(
            kind="daily_summary",
            daily_summary_id=summary.id,
            status="pending" if period is None else "held",
            unreachable_period_id=period.id if period is not None else None,
            silent=quiet,
            mentioned=settings.discord_mentions.daily_summary and not quiet,
            queued_at=now,
        )
    )
    session.flush()
    return summary
