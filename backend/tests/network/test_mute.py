"""AC4: a muted device's changes send nothing to chat or the channel, and their Activity
entries read "No alert. Muted until <time>." (R39, Q13)."""

from datetime import timedelta

from app.network.devices import mute_device

from .conftest import T0, alerts, at, chat, check, configure, device_for, host

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")


def watched_printer(db, channel) -> None:
    configure(db, watch_new_devices=True)
    check(db, channel, 0, PRINTER_HERE)
    device_for(db, PRINTER).name = "Office printer"


def down_and_up(db, channel) -> None:
    """Misses from 60 s, Down at 240 s, Up at 300 s."""
    for second in (60, 120, 180, 240):
        check(db, channel, second)
    check(db, channel, 300, PRINTER_HERE)


def test_a_muted_device_sends_nothing_to_chat_or_the_channel(confirmed, channel):
    watched_printer(confirmed, channel)
    mute_device(confirmed, device_for(confirmed, PRINTER).id, 60, at(30), "web")

    down_and_up(confirmed, channel)

    held = [a for a in alerts(confirmed) if a.kind in ("down", "up")]
    assert [(a.kind, a.sent_at, a.reason_not_sent) for a in held] == [
        ("down", None, "No alert. Muted until 1:00 PM."),
        ("up", None, "No alert. Muted until 1:00 PM."),
    ]
    assert chat(confirmed) == []
    assert channel.posts == []
    assert device_for(confirmed, PRINTER).state == "up"  # history is still recorded


def test_the_activity_entries_read_muted_until(confirmed, channel, signed_in):
    watched_printer(confirmed, channel)
    mute_device(confirmed, device_for(confirmed, PRINTER).id, 60, at(30), "web")
    down_and_up(confirmed, channel)

    response = signed_in.get("/api/v1/network/activity", params={"kind": "state"})

    assert response.status_code == 200
    rows = [
        (e["after"]["state"], e["alert"]["reason_not_sent"]) for e in response.json()["entries"]
    ]
    assert rows == [
        ("up", "No alert. Muted until 1:00 PM."),
        ("down", "No alert. Muted until 1:00 PM."),
    ]


def test_a_mute_ending_on_another_day_names_the_day(confirmed, channel):
    watched_printer(confirmed, channel)
    mute_device(confirmed, device_for(confirmed, PRINTER).id, 24 * 60, at(30), "web")

    down_and_up(confirmed, channel)

    assert alerts(confirmed)[-1].reason_not_sent == "No alert. Muted until Dec 2, 12:00 PM."


def test_alerts_are_sent_again_once_the_mute_has_ended(confirmed, channel):
    watched_printer(confirmed, channel)
    device_for(confirmed, PRINTER).muted_until = T0 + timedelta(seconds=200)

    down_and_up(confirmed, channel)

    assert [(a.kind, a.sent_at) for a in alerts(confirmed) if a.kind in ("down", "up")] == [
        ("down", at(240)),
        ("up", at(300)),
    ]
    assert len(channel.posts) == 2
