"""How times and lengths are written in alert text, chat and Discord messages, in the home's
time zone (`TZ`). Kept apart from `alerts.py` so the Discord renderer can use them without
importing the alert rules."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import get_settings
from app.network.settings import QuietHours


def local(at: datetime) -> datetime:
    return at.astimezone(ZoneInfo(get_settings().tz))


def clock(at: datetime) -> str:
    """6:49 PM, in the home's time zone."""
    return local(at).strftime("%I:%M %p").lstrip("0")


def time_of_day(at: time) -> str:
    """7:00 AM."""
    return at.strftime("%I:%M %p").lstrip("0")


def in_quiet_hours(quiet: QuietHours | None, at: datetime) -> bool:
    """Whether `at`, in the home's time zone, falls in quiet hours. They may span midnight:
    11:00 PM to 7:00 AM covers 11:00 PM up to, not including, 7:00 AM."""
    if quiet is None:
        return False
    now = local(at).time().replace(tzinfo=None)
    start, end = quiet.start.replace(tzinfo=None), quiet.end.replace(tzinfo=None)
    if start < end:
        return start <= now < end
    return now >= start or now < end


def clock_on(at: datetime, now: datetime) -> str:
    """6:49 PM today, or Dec 24, 6:49 PM on another day."""
    if local(at).date() == local(now).date():
        return clock(at)
    return f"{local(at).strftime('%b')} {local(at).day}, {clock(at)}"


def length(span: timedelta) -> str:
    """47 minutes; 3 hours 12 minutes; 2 days 4 hours."""
    minutes = max(1, round(span.total_seconds() / 60))

    def unit(count: int, word: str) -> str:
        return f"{count} {word}{'s' if count != 1 else ''}"

    if minutes < 60:
        return unit(minutes, "minute")
    hours, rest = divmod(minutes, 60)
    if hours < 24:
        return unit(hours, "hour") + (f" {unit(rest, 'minute')}" if rest else "")
    days, hours = divmod(hours, 24)
    return unit(days, "day") + (f" {unit(hours, 'hour')}" if hours else "")
