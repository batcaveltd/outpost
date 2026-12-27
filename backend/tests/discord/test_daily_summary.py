"""AC1: at the set time the monitor writes one summary of the day before, in the instance's
time zone, with the content of R43 (one line after a quiet day, R44), to chat in Outpost and
to the Discord queue (R42, R45)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.chat.models import ChatMessage
from app.config import get_settings
from app.discord.daily_summary import write_due_summary
from app.discord.models import DailySummary, DiscordMessage
from app.network.models import Activity, NoDataPeriod
from app.network.monitor import tick
from tests.network.conftest import (
    GATEWAY,
    RecordingScanner,
    at,
    check,
    configure,
    device_for,
    host,
    scan,
)

from .conftest import CHRIS, deliver, embed

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
# T0 is Tuesday December 1, 12:00 PM UTC; its summary is due Wednesday at 8:00 AM.
DUE = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)


def known_devices(db, channel) -> None:
    """The printer (watched, named) and the TV, both first seen the day before T0."""
    check(db, channel, -86400, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.review_state, printer.watched, printer.state = (
        "Office printer",
        "kept",
        True,
        "up",
    )
    tv = device_for(db, TV_HERE.hardware_address)
    tv.name, tv.review_state = "Living room TV", "kept"
    router = device_for(db, GATEWAY.hardware_address)
    router.name, router.review_state = "Router", "kept"


def busy_day(db, channel) -> None:
    """Tuesday: the printer is down from 12:01 PM to 12:10 PM, the plug joins at 12:05 PM, and
    the monitor has no data from 2:00 PM to 2:25 PM."""
    known_devices(db, channel)
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    check(db, channel, 300, TV_HERE, PLUG_HERE)
    check(db, channel, 600, PRINTER_HERE, TV_HERE, PLUG_HERE)
    db.add(
        NoDataPeriod(reason="monitor_off", started_at=at(2 * 3600), ended_at=at(2 * 3600 + 25 * 60))
    )
    db.flush()


def summary_rows(db) -> list[DailySummary]:
    db.flush()
    return list(db.scalars(select(DailySummary)))


def posted_summary(db, api, when: datetime) -> dict[str, object]:
    [body] = [b for b in deliver(db, api, when) if embed(b)["title"].startswith("Yesterday")]
    return body


def test_the_monitor_writes_one_summary_once_the_set_time_has_passed(db, discord_on):
    known_devices(db, discord_on)
    scanner = RecordingScanner(scan(PRINTER_HERE, TV_HERE))

    tick(db, scanner, lambda: DUE - timedelta(minutes=1))
    assert summary_rows(db) == []

    tick(db, scanner, lambda: DUE)
    tick(db, scanner, lambda: DUE + timedelta(minutes=5))

    [summary] = summary_rows(db)
    assert (summary.day.isoformat(), summary.due_at) == ("2026-12-01", DUE)


def test_the_summary_follows_the_time_in_settings(db, discord_on):
    configure(db, daily_summary_time="06:30:00")

    assert write_due_summary(db, datetime(2026, 12, 2, 6, 29, tzinfo=UTC)) is None
    summary = write_due_summary(db, datetime(2026, 12, 2, 6, 30, tzinfo=UTC))

    assert summary is not None and summary.due_at == datetime(2026, 12, 2, 6, 30, tzinfo=UTC)


def test_the_summary_states_what_happened_the_day_before(db, discord_on, discord_api):
    busy_day(db, discord_on)

    write_due_summary(db, DUE)
    body = posted_summary(db, discord_api, DUE + timedelta(seconds=2))

    e = embed(body)
    assert e["title"] == "Yesterday, Tuesday December 1"
    assert [(f["name"], f["value"]) for f in e["fields"]] == [
        ("Watched devices", "1 of 1 is up now."),
        ("Outages", "Office printer, 12:01 PM to 12:10 PM, 9 minutes"),
        ("New devices", "1 joined: an unnamed TP-Link device, waiting for review."),
        ("Waiting for review", "1 device. It has waited 19 hours 55 minutes."),
        ("Monitor", "No data for 25 minutes: 2:00 PM to 2:25 PM."),
    ]


def test_the_summary_appears_in_chat_and_activity_when_it_is_written(db, discord_on):
    busy_day(db, discord_on)

    write_due_summary(db, DUE)

    [message] = db.scalars(select(ChatMessage).where(ChatMessage.kind == "daily_summary")).all()
    assert (message.at, message.author) == (DUE, "outpost")
    assert message.text == (
        "Yesterday, Tuesday December 1. 1 of 1 watched device is up now. 1 outage: Office "
        "printer, 12:01 PM to 12:10 PM, 9 minutes. 1 new device: an unnamed TP-Link device, "
        "waiting for review. 1 device is waiting for review; it has waited 19 hours 55 "
        "minutes. No data for 25 minutes: 2:00 PM to 2:25 PM."
    )
    [entry] = db.scalars(select(Activity).where(Activity.kind == "daily_summary")).all()
    assert (entry.at, entry.source, entry.detail) == (
        DUE,
        "monitor",
        "Summary for Tuesday December 1.",
    )
    [row] = db.scalars(select(DiscordMessage).where(DiscordMessage.kind == "daily_summary")).all()
    assert (row.status, row.queued_at, row.mentioned) == ("pending", DUE, False)


def test_a_quiet_day_is_one_line_and_still_posted(db, discord_on, discord_api):
    known_devices(db, discord_on)
    next_day = DUE + timedelta(days=1)

    write_due_summary(db, next_day)
    body = posted_summary(db, discord_api, next_day + timedelta(seconds=2))

    e = embed(body)
    assert e["title"] == "Yesterday, Wednesday December 2: all quiet."
    assert e["description"] == (
        "1 of 1 watched device is up now. No outages, no new devices, no gaps."
    )
    assert "fields" not in e
    [summary] = summary_rows(db)
    assert summary.status == "posted"


def test_the_day_is_midnight_to_midnight_in_the_instances_time_zone(
    db, discord_on, discord_api, monkeypatch
):
    monkeypatch.setattr(get_settings(), "tz", "America/New_York")
    known_devices(db, discord_on)
    # The plug joins at 3:00 AM UTC on December 2, which is 10:00 PM on December 1 in New York.
    check(db, discord_on, 15 * 3600, PRINTER_HERE, TV_HERE, PLUG_HERE)

    # 8:00 AM in New York is 1:00 PM UTC.
    assert write_due_summary(db, datetime(2026, 12, 2, 12, 59, tzinfo=UTC)) is None
    summary = write_due_summary(db, datetime(2026, 12, 2, 13, 0, tzinfo=UTC))

    assert summary is not None and summary.day.isoformat() == "2026-12-01"
    assert ("New devices", "1 joined: an unnamed TP-Link device, waiting for review.") in [
        tuple(field) for field in summary.fields
    ]


def test_the_summary_mentions_the_linked_account_only_when_settings_say_so(
    db, discord_on, discord_api
):
    configure(db, discord_mentions={"daily_summary": True})

    write_due_summary(db, DUE)
    body = posted_summary(db, discord_api, DUE + timedelta(seconds=2))

    assert body["content"] == f"<@{CHRIS['id']}>"


def test_no_second_summary_is_written_for_the_same_day(db, discord_on):
    write_due_summary(db, DUE)
    assert write_due_summary(db, DUE + timedelta(hours=3)) is None

    db.flush()
    assert db.scalar(select(func.count()).select_from(DailySummary)) == 1
