"""AC1: an alert inside quiet hours is stored in chat and not posted, and the first check after
quiet hours end posts one summary (R54). Tests run in UTC; T0 is 12:00 PM."""

from datetime import UTC, datetime, time

from app.config import get_settings
from app.network.alerts import CHANNEL_OFF, in_quiet_hours
from app.network.settings import QuietHours, read_settings

from .conftest import TOPIC, Channel, alerts, at, chat, check, configure, device_for, host

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV = "a8:23:fe:70:70:70"
TV_HERE = host(TV, "192.168.1.70", "LG")

# 12:02 PM to 12:20 PM: the printer's Down at 240 s (12:04) falls inside.
QUIET = {"start": "12:02", "end": "12:20"}
QUIET_ENDS = 1200


def watched_printer(db, channel: Channel) -> None:
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.review_state = "Office printer", "kept"
    printer.watched, printer.state = True, "up"


def down_at_240(db, channel: Channel) -> None:
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)


def sent(db) -> list:
    return [a for a in alerts(db) if a.kind != "new_device"]


def test_quiet_hours_are_off_by_default(confirmed):
    assert read_settings(confirmed).values.quiet_hours is None


def test_an_alert_in_quiet_hours_goes_to_chat_and_is_not_posted(confirmed, channel):
    configure(confirmed, quiet_hours=QUIET)
    watched_printer(confirmed, channel)

    down_at_240(confirmed, channel)

    [alert] = sent(confirmed)
    assert alert.kind == "down"
    assert alert.sent_at == at(240)
    assert alert.held_at == at(240)
    assert alert.channel_posted_at is None
    assert alert.channel_note == "Held for quiet hours. In the 12:20 PM summary."
    assert [(m.kind, m.alert_id) for m in chat(confirmed)] == [("alert", alert.id)]
    assert channel.posts == []


def test_nothing_is_posted_while_quiet_hours_last(confirmed, channel):
    configure(confirmed, quiet_hours=QUIET)
    watched_printer(confirmed, channel)
    down_at_240(confirmed, channel)

    for second in range(300, QUIET_ENDS, 60):
        check(confirmed, channel, second, TV_HERE)

    assert channel.posts == []
    assert sent(confirmed)[0].summary_at is None


def test_the_first_check_after_quiet_hours_end_posts_one_summary(confirmed, channel):
    configure(confirmed, quiet_hours=QUIET)
    watched_printer(confirmed, channel)
    down_at_240(confirmed, channel)
    check(confirmed, channel, 600, PRINTER_HERE, TV_HERE)  # back up at 12:10, still quiet

    check(confirmed, channel, QUIET_ENDS, PRINTER_HERE, TV_HERE)

    down, up = sent(confirmed)
    assert channel.posts == [
        (
            TOPIC,
            "2 alerts during quiet hours",
            f"12:04 PM: {down.text}\n12:10 PM: {up.text}",
        )
    ]
    for alert in (down, up):
        assert alert.summary_at == at(QUIET_ENDS)
        assert alert.channel_posted_at == at(QUIET_ENDS)
        assert alert.channel_note == "Held for quiet hours. In the 12:20 PM summary."


def test_the_summary_is_posted_only_once(confirmed, channel):
    configure(confirmed, quiet_hours=QUIET)
    watched_printer(confirmed, channel)
    down_at_240(confirmed, channel)

    for second in (QUIET_ENDS, QUIET_ENDS + 60, QUIET_ENDS + 120):
        check(confirmed, channel, second, TV_HERE)

    assert len(channel.posts) == 1


def test_an_alert_outside_quiet_hours_is_posted_at_once(confirmed, channel):
    configure(confirmed, quiet_hours={"start": "13:00", "end": "14:00"})
    watched_printer(confirmed, channel)

    down_at_240(confirmed, channel)

    [alert] = sent(confirmed)
    assert alert.held_at is None
    assert alert.channel_posted_at == at(240)
    assert len(channel.posts) == 1


def test_with_phone_notifications_off_nothing_is_held_or_summarized(confirmed, channel):
    configure(confirmed, quiet_hours=QUIET, phone_notifications=False)
    watched_printer(confirmed, channel)
    down_at_240(confirmed, channel)

    check(confirmed, channel, QUIET_ENDS, TV_HERE)

    [alert] = sent(confirmed)
    assert alert.held_at is None
    assert alert.channel_note == CHANNEL_OFF
    assert channel.posts == []


def test_a_failed_summary_is_recorded_and_not_retried(confirmed):
    configure(confirmed, ntfy_topic_url=TOPIC, quiet_hours=QUIET)
    channel = Channel(status=500)
    watched_printer(confirmed, channel)
    down_at_240(confirmed, channel)

    check(confirmed, channel, QUIET_ENDS, TV_HERE)
    check(confirmed, channel, QUIET_ENDS + 60, TV_HERE)

    [alert] = sent(confirmed)
    assert len(channel.posts) == 1
    assert alert.summary_at == at(QUIET_ENDS)
    assert alert.channel_posted_at is None
    assert alert.channel_note == (
        "Held for quiet hours. Summary not posted: The notification channel answered 500."
    )


def test_activity_says_the_alert_was_held(confirmed, channel, signed_in):
    configure(confirmed, quiet_hours=QUIET)
    watched_printer(confirmed, channel)
    down_at_240(confirmed, channel)
    confirmed.commit()

    entries = signed_in.get("/api/v1/network/activity", params={"kind": "state"}).json()["entries"]

    down = next(e for e in entries if e["alert"] and e["alert"]["kind"] == "down")
    assert down["alert"]["channel_note"] == "Held for quiet hours. In the 12:20 PM summary."


OVERNIGHT = QuietHours(start=time(23, 0), end=time(7, 0))


def utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, 1, hour, minute, tzinfo=UTC)


def test_overnight_quiet_hours_span_midnight():
    assert in_quiet_hours(OVERNIGHT, utc(23, 0))
    assert in_quiet_hours(OVERNIGHT, utc(2, 30))
    assert in_quiet_hours(OVERNIGHT, utc(6, 59))


def test_overnight_quiet_hours_end_at_their_end_time():
    assert not in_quiet_hours(OVERNIGHT, utc(7, 0))
    assert not in_quiet_hours(OVERNIGHT, utc(12, 0))
    assert not in_quiet_hours(OVERNIGHT, utc(22, 59))


def test_quiet_hours_are_read_in_the_homes_time_zone(monkeypatch):
    monkeypatch.setattr(get_settings(), "tz", "America/New_York")

    # 04:00 UTC is 11:00 PM in New York; 12:00 UTC is 7:00 AM there.
    assert in_quiet_hours(OVERNIGHT, utc(4, 0))
    assert not in_quiet_hours(OVERNIGHT, utc(12, 0))


def test_no_quiet_hours_means_never_quiet():
    assert not in_quiet_hours(None, utc(2, 0))
