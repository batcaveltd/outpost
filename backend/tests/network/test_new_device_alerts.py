"""AC2: a new hardware address after the first scan alerts with maker, reported name and IP
(R23, R52); a Not recognized device alerts on return only after a gap longer than its
down-after time, and only while the setting is on (R31)."""

from sqlalchemy import select

from app.network.models import Activity

from .conftest import TOPIC, alerts, at, chat, check, configure, device_for, host

ESP = host("a4:cf:12:4f:2a:90", "192.168.1.83", "Espressif", "esp-4f2a")
STRANGER = "7c:9e:bd:55:01:3a"
STRANGER_HERE = host(STRANGER, "192.168.1.112")


def test_the_first_scan_sends_no_alert_and_says_why(confirmed, channel):
    check(confirmed, channel, 0, ESP)

    found = alerts(confirmed)
    assert [(a.kind, a.sent_at, a.reason_not_sent) for a in found] == [
        ("new_device", None, "No alert. Found by the first scan."),
        ("new_device", None, "No alert. Found by the first scan."),  # the router itself
    ]
    assert chat(confirmed) == []
    assert channel.posts == []


def test_a_new_hardware_address_after_the_first_scan_sends_an_alert(confirmed, channel):
    check(confirmed, channel, 0)

    check(confirmed, channel, 60, ESP)

    [alert] = [a for a in alerts(confirmed) if a.sent_at is not None]
    assert alert.kind == "new_device"
    assert alert.text == (
        "A new device joined at 12:01 PM. Maker: Espressif. "
        "It reports itself as esp-4f2a, at 192.168.1.83."
    )
    assert alert.sent_at == at(60)
    assert channel.posts == [(TOPIC, "A new device joined at 12:01 PM", alert.text)]
    assert [m.alert_id for m in chat(confirmed)] == [alert.id]
    assert device_for(confirmed, ESP.hardware_address).review_state == "new"


def test_an_unknown_maker_and_name_read_unknown(confirmed, channel):
    check(confirmed, channel, 0)

    check(confirmed, channel, 60, host("da:31:7b:02:c4:6e", "192.168.1.97"))

    [alert] = [a for a in alerts(confirmed) if a.sent_at is not None]
    assert "Maker: Unknown. It reports itself as Unknown, at 192.168.1.97." in alert.text


def not_recognized_stranger(db, channel) -> None:
    """A device on the first scan at 0 s, marked Not recognized, that leaves at 60 s."""
    check(db, channel, 0, STRANGER_HERE)
    device_for(db, STRANGER).review_state = "not_recognized"
    check(db, channel, 60)
    assert device_for(db, STRANGER).state == "away"


def sent(db) -> list:
    return [a for a in alerts(db) if a.sent_at is not None]


def test_a_not_recognized_device_back_after_its_down_after_time_sends_an_alert(confirmed, channel):
    not_recognized_stranger(confirmed, channel)

    check(confirmed, channel, 300, STRANGER_HERE)  # 300 s since it last answered, over 3 min

    [alert] = sent(confirmed)
    assert alert.kind == "rejoin"
    assert alert.text == (
        "Unnamed device, a device you marked Not recognized, rejoined at 192.168.1.112 "
        "at 12:05 PM. It had been away for 5 minutes."
    )
    assert [p[2] for p in channel.posts] == [alert.text]
    entry = confirmed.get_one(Activity, alert.activity_id)
    assert entry.kind == "device_rejoined"
    assert entry.detail == "A device you marked Not recognized rejoined at 192.168.1.112."
    assert device_for(confirmed, STRANGER).state == "online"


def test_a_not_recognized_device_back_after_a_shorter_gap_is_recorded_without_alert(
    confirmed, channel
):
    not_recognized_stranger(confirmed, channel)

    check(confirmed, channel, 120, STRANGER_HERE)  # 120 s since it last answered

    assert sent(confirmed) == []
    assert channel.posts == []
    back = confirmed.scalars(
        select(Activity).where(
            Activity.kind == "state_changed", Activity.after["state"].astext == "online"
        )
    ).one()
    assert back.at == at(120)


def test_a_not_recognized_device_rejoining_sends_nothing_while_the_setting_is_off(
    confirmed, channel
):
    configure(confirmed, alert_on_not_recognized_rejoin=False)
    not_recognized_stranger(confirmed, channel)

    check(confirmed, channel, 300, STRANGER_HERE)

    [rejoin] = [a for a in alerts(confirmed) if a.kind == "rejoin"]
    assert rejoin.sent_at is None
    assert rejoin.reason_not_sent == (
        "No alert. Alerts for Not recognized devices rejoining are off in Settings."
    )
    assert chat(confirmed) == []
    assert channel.posts == []


def test_a_device_still_new_back_after_a_long_gap_sends_no_rejoin_alert(confirmed, channel):
    check(confirmed, channel, 0, STRANGER_HERE)
    check(confirmed, channel, 60)

    check(confirmed, channel, 600, STRANGER_HERE)

    assert sent(confirmed) == []
