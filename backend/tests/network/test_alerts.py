"""AC1: one Down alert, then one Up alert with the outage length; each is a chat message and a
post to the notification channel (R11, R12, R51, R52)."""

from app.network.models import Activity

from .conftest import (
    TOPIC,
    Channel,
    at,
    chat,
    check,
    configure,
    device_for,
    host,
)
from .conftest import alerts as found_alerts


def alerts(db) -> list:
    """Alerts about Up and Down; the first scan's new devices also have (unsent) rows."""
    return [a for a in found_alerts(db) if a.kind != "new_device"]


PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother", "BRN008077")
TV = "a8:23:fe:70:70:70"
TV_HERE = host(TV, "192.168.1.70", "LG")


def watched_printer(db, channel: Channel) -> None:
    """A printer named Office printer, watched, answering from 0 s (the first scan)."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.review_state = "Office printer", "kept"
    printer.watched, printer.state = True, "up"


def printer_goes_down(db, channel: Channel) -> None:
    """Misses from 60 s; Down at 240 s, the first check past 3 minutes."""
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)


def test_a_down_transition_sends_one_down_alert_to_chat_and_the_channel(confirmed, channel):
    watched_printer(confirmed, channel)

    printer_goes_down(confirmed, channel)

    [alert] = alerts(confirmed)
    assert alert.kind == "down"
    assert alert.text == "Office printer is down. It stopped answering at 12:01 PM."
    assert alert.sent_at == at(240)
    assert alert.channel_posted_at == at(240)
    assert [(m.kind, m.author, m.text, m.alert_id) for m in chat(confirmed)] == [
        ("alert", "outpost", alert.text, alert.id)
    ]
    assert channel.posts == [(TOPIC, "Office printer is down", alert.text)]


def test_a_device_that_stays_down_sends_no_second_down_alert(confirmed, channel):
    watched_printer(confirmed, channel)
    printer_goes_down(confirmed, channel)

    for second in range(300, 1201, 60):
        check(confirmed, channel, second, TV_HERE)

    assert [a.kind for a in alerts(confirmed)] == ["down"]
    assert len(channel.posts) == 1


def test_the_next_answer_sends_one_up_alert_stating_how_long_it_was_down(confirmed, channel):
    watched_printer(confirmed, channel)
    printer_goes_down(confirmed, channel)

    check(confirmed, channel, 1020, PRINTER_HERE, TV_HERE)  # the outage ran 60 s to 1020 s
    check(confirmed, channel, 1080, PRINTER_HERE, TV_HERE)

    down, up = alerts(confirmed)
    assert up.kind == "up"
    assert up.text == "Office printer is back up. It was down for 16 minutes, from 12:01 PM."
    assert up.sent_at == at(1020)
    assert [m.text for m in chat(confirmed)] == [down.text, up.text]
    assert [post[2] for post in channel.posts] == [down.text, up.text]
    assert device_for(confirmed, PRINTER).state == "up"


def test_the_down_activity_entry_says_when_it_counted_as_down(confirmed, channel):
    watched_printer(confirmed, channel)

    printer_goes_down(confirmed, channel)

    [alert] = alerts(confirmed)
    entry = confirmed.get_one(Activity, alert.activity_id)
    assert (entry.kind, entry.at) == ("state_changed", at(240))
    assert entry.detail == "Stopped answering. Counted as down at 12:04 PM, after 3 minutes."
    assert alert.changed_at == at(240)


def test_a_device_that_is_not_watched_raises_no_alert(confirmed, channel):
    check(confirmed, channel, 0, PRINTER_HERE, TV_HERE)

    for second in (60, 120, 180, 240, 300):
        check(confirmed, channel, second, PRINTER_HERE)
    check(confirmed, channel, 360, PRINTER_HERE, TV_HERE)

    assert device_for(confirmed, TV).state == "online"
    assert [a.kind for a in alerts(confirmed) if a.sent_at is not None] == []
    assert channel.posts == []


def test_an_alert_the_channel_refuses_is_still_in_chat_with_the_reason(confirmed):
    configure(confirmed, ntfy_topic_url=TOPIC)
    refusing = Channel(status=503)
    watched_printer(confirmed, refusing)

    printer_goes_down(confirmed, refusing)

    [alert] = alerts(confirmed)
    assert alert.sent_at == at(240)
    assert alert.channel_posted_at is None
    assert alert.channel_note == "Not posted: The notification channel answered 503."
    assert [m.alert_id for m in chat(confirmed)] == [alert.id]


def test_without_a_channel_in_settings_the_alert_goes_to_chat_only(confirmed):
    silent = Channel()
    watched_printer(confirmed, silent)

    printer_goes_down(confirmed, silent)

    [alert] = alerts(confirmed)
    assert alert.sent_at == at(240)
    assert alert.channel_note == "Not posted: no notification channel is set in Settings."
    assert silent.posts == []
    assert len(chat(confirmed)) == 1


def test_with_phone_notifications_off_the_alert_goes_to_chat_only(confirmed, channel):
    configure(confirmed, phone_notifications=False)
    watched_printer(confirmed, channel)

    printer_goes_down(confirmed, channel)

    [alert] = alerts(confirmed)
    assert alert.channel_note == "Not posted: phone notifications are off in Settings."
    assert channel.posts == []
    assert len(chat(confirmed)) == 1
