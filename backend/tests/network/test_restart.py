"""AC5: after a heartbeat gap the monitor sends no Up or Down alert for changes during the gap
and stores one chat summary that is not posted to the channel (R21, Q15)."""

from app.network.models import Activity
from app.network.monitor import note_heartbeat

from .conftest import alerts, at, chat, check, configure, device_for, host

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV = "a8:23:fe:70:70:70"
TV_HERE = host(TV, "192.168.1.70", "LG")
ESP = host("a4:cf:12:4f:2a:90", "192.168.1.83", "Espressif", "esp-4f2a")


def printer_down_before_the_gap(db, channel) -> None:
    """A watched printer Down at 240 s (alert sent), and the Living room TV online."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    device_for(db, TV).name = "Living room TV"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    assert printer.state == "down"


def restart(db, channel, seconds: int, *hosts) -> None:
    """The monitor comes back at `seconds`: the heartbeat finds the gap, then a check runs."""
    note_heartbeat(db, at(seconds))
    check(db, channel, seconds, *hosts)


def test_changes_during_the_gap_send_no_up_or_down_alert(confirmed, channel):
    printer_down_before_the_gap(confirmed, channel)
    posts_before = list(channel.posts)

    restart(confirmed, channel, 1560, PRINTER_HERE)  # printer back, TV gone

    up = alerts(confirmed)[-1]
    assert (up.kind, up.sent_at) == ("up", None)
    assert up.reason_not_sent == (
        "No alert. It changed while the monitor was off; see the restart summary in chat."
    )
    assert channel.posts == posts_before
    assert (device_for(confirmed, PRINTER).state, device_for(confirmed, TV).state) == (
        "up",
        "away",
    )


def test_one_summary_in_chat_lists_what_changed_and_is_not_posted(confirmed, channel):
    printer_down_before_the_gap(confirmed, channel)
    posts_before = list(channel.posts)

    restart(confirmed, channel, 1560, PRINTER_HERE)
    check(confirmed, channel, 1620, PRINTER_HERE)

    summaries = [m for m in chat(confirmed) if m.kind == "summary"]
    assert [m.text for m in summaries] == [
        "The monitor was off for 22 minutes, until 12:26 PM. No up or down alerts were sent "
        "for that time. On restart, 2 devices had changed: Living room TV was away; "
        "Office printer was back up."
    ]
    [summary] = summaries
    assert summary.alert_id is None
    entry = confirmed.get_one(Activity, summary.activity_id)
    assert (entry.kind, entry.detail) == ("no_data", "No data for 22 minutes: the monitor was off.")
    assert channel.posts == posts_before


def test_a_restart_where_nothing_changed_still_posts_one_summary_in_chat(confirmed, channel):
    printer_down_before_the_gap(confirmed, channel)

    restart(confirmed, channel, 1560, TV_HERE)

    [summary] = [m for m in chat(confirmed) if m.kind == "summary"]
    assert summary.text.endswith("On restart, nothing had changed.")


def test_a_new_device_found_on_restart_still_sends_its_alert(confirmed, channel):
    printer_down_before_the_gap(confirmed, channel)

    restart(confirmed, channel, 1560, TV_HERE, ESP)

    new = alerts(confirmed)[-1]
    assert (new.kind, new.sent_at) == ("new_device", at(1560))
    assert channel.posts[-1][2] == new.text


def test_changes_after_the_first_check_alert_as_usual(confirmed, channel):
    configure(confirmed, check_interval_seconds=60)
    printer_down_before_the_gap(confirmed, channel)
    restart(confirmed, channel, 1560, PRINTER_HERE, TV_HERE)

    for second in (1620, 1680, 1740, 1800):
        check(confirmed, channel, second, TV_HERE)

    down = alerts(confirmed)[-1]
    assert (down.kind, down.sent_at) == ("down", at(1800))
