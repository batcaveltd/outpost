"""AC4: mentions follow Mention me for (R14); alerts in quiet hours are posted without a
notification or mention, with one mentioning summary when quiet hours end (R16); the restart
summary and No data messages are posted without a mention (R15)."""

from app.discord.render import SUPPRESS_NOTIFICATIONS
from app.network.monitor import note_heartbeat
from tests.network.conftest import at, check, configure, device_for, host, scan

from .conftest import CHRIS, deliver, embed, outbox, words

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
MENTION = f"<@{CHRIS['id']}>"
# T0 is 12:00 UTC; tests run in UTC. These quiet hours cover 12:00 to 12:30.
QUIET = {"start": "11:00:00", "end": "12:30:00"}


def watched_printer(db, channel) -> None:
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"


def down_new_and_up(db, channel) -> None:
    """Down at 240 s, a new plug at 300 s, the printer back up at 360 s."""
    watched_printer(db, channel)
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    check(db, channel, 300, TV_HERE, PLUG_HERE)
    check(db, channel, 360, PRINTER_HERE, TV_HERE, PLUG_HERE)


def mentioned(body: dict[str, object]) -> bool:
    is_mentioned = body["content"] == MENTION
    allowed = body["allowed_mentions"]
    assert allowed == ({"parse": [], "users": [CHRIS["id"]]} if is_mentioned else {"parse": []})
    return is_mentioned


def silent(body: dict[str, object]) -> bool:
    return body.get("flags") == SUPPRESS_NOTIFICATIONS


def test_by_default_down_and_new_device_alerts_mention_and_up_alerts_do_not(
    db, discord_on, discord_api
):
    down_new_and_up(db, discord_on)

    bodies = deliver(db, discord_api, at(361))

    assert [(embed(b)["title"], mentioned(b), silent(b)) for b in bodies] == [
        ("Office printer is down.", True, False),
        ("A new device joined.", True, False),
        ("Office printer is back up.", False, False),
    ]


def test_mention_me_for_decides_each_kind(db, discord_on, discord_api):
    configure(
        db,
        discord_mentions={"down": False, "new_devices": False, "up": True, "daily_summary": False},
    )
    down_new_and_up(db, discord_on)

    bodies = deliver(db, discord_api, at(361))

    assert [mentioned(b) for b in bodies] == [False, False, True]


def test_a_not_recognized_rejoin_follows_the_new_devices_choice(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE)
    check(db, discord_on, 60, TV_HERE, PLUG_HERE)
    device_for(db, PLUG_HERE.hardware_address).review_state = "not_recognized"
    check(db, discord_on, 120, TV_HERE)
    deliver(db, discord_api, at(121))
    configure(db, discord_mentions={"new_devices": False})

    check(db, discord_on, 420, TV_HERE, PLUG_HERE)

    [rejoin] = deliver(db, discord_api, at(421))
    assert embed(rejoin)["title"] == "Unnamed device rejoined."
    assert not mentioned(rejoin)


def test_alerts_in_quiet_hours_are_posted_without_a_notification_or_mention(
    db, discord_on, discord_api
):
    configure(db, quiet_hours=QUIET)
    down_new_and_up(db, discord_on)

    bodies = deliver(db, discord_api, at(361))

    assert [(mentioned(b), silent(b)) for b in bodies] == [(False, True)] * 3
    assert all(row.silent and not row.mentioned for row in outbox(db))


def test_one_summary_that_mentions_is_posted_when_quiet_hours_end(db, discord_on, discord_api):
    configure(db, quiet_hours=QUIET)
    down_new_and_up(db, discord_on)
    deliver(db, discord_api, at(361))

    check(db, discord_on, 1800, PRINTER_HERE, TV_HERE, PLUG_HERE)  # 12:30, quiet hours over

    [summary] = deliver(db, discord_api, at(1801))
    assert mentioned(summary) and not silent(summary)
    e = embed(summary)
    assert e["title"] == "While quiet hours were on, 11:00 AM to 12:30 PM"
    assert e["description"] == "\n".join(
        [
            "12:04 PM: Office printer is down. It stopped answering at 12:01 PM.",
            "12:05 PM: A new device joined at 12:05 PM. Maker: TP-Link. It reports itself "
            "as HS103, at 192.168.1.88.",
            "12:06 PM: Office printer is back up. It was down for 5 minutes, from 12:01 PM.",
        ]
    )
    assert e["footer"] == {
        "text": "The 3 alerts were posted here at the time, without a notification."
    }


def test_the_quiet_hours_summary_is_posted_once(db, discord_on, discord_api):
    configure(db, quiet_hours=QUIET)
    down_new_and_up(db, discord_on)
    check(db, discord_on, 1800, PRINTER_HERE, TV_HERE, PLUG_HERE)
    check(db, discord_on, 1860, PRINTER_HERE, TV_HERE, PLUG_HERE)
    check(db, discord_on, 1920, PRINTER_HERE, TV_HERE, PLUG_HERE)

    kinds = [row.kind for row in outbox(db)]

    assert kinds.count("quiet_summary") == 1


def test_no_summary_is_queued_while_quiet_hours_last(db, discord_on, discord_api):
    configure(db, quiet_hours=QUIET)
    down_new_and_up(db, discord_on)
    check(db, discord_on, 1740, PRINTER_HERE, TV_HERE, PLUG_HERE)  # 12:29

    assert "quiet_summary" not in [row.kind for row in outbox(db)]


def test_no_summary_follows_quiet_hours_without_alerts(db, discord_on, discord_api):
    configure(db, quiet_hours=QUIET)
    watched_printer(db, discord_on)
    check(db, discord_on, 1800, PRINTER_HERE, TV_HERE)

    assert outbox(db) == []


def test_the_restart_summary_is_posted_without_a_mention(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    note_heartbeat(db, at(1500))
    check(db, discord_on, 1500, PRINTER_HERE, TV_HERE)

    bodies = deliver(db, discord_api, at(1501))

    by_title = {embed(b)["title"]: b for b in bodies}
    restart = by_title["The monitor was off."]
    assert not mentioned(restart) and not silent(restart)
    assert "The monitor was off for 25 minutes, until 12:25 PM." in words(restart)


def test_a_no_data_period_is_posted_without_a_mention(db, discord_on, discord_api):
    from app.network.checks import run_check

    watched_printer(db, discord_on)
    for second in (60, 120, 180):
        run_check(db, scan(router=False), at(second), notifier=discord_on.notifier)
    check(db, discord_on, 240, PRINTER_HERE, TV_HERE)

    [body] = deliver(db, discord_api, at(241))

    assert embed(body)["title"] == "The monitor had no data."
    assert embed(body)["description"] == (
        "No data for 3 minutes: the monitor could not reach the router."
    )
    assert not mentioned(body) and not silent(body)
