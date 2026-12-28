"""AC3: when Discord can be reached again, one catch-up message lists each held alert with
the time it happened (R48), mentions the linked account as R57 says, and a device still down
gets its own outage message after it (R49)."""

from sqlalchemy import select

from app.discord.render import SUPPRESS_NOTIFICATIONS
from app.network.models import Activity
from tests.network.conftest import at, check, configure, device_for, host

from .conftest import CHRIS, embed, open_periods, outbox, service

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
MENTION = f"<@{CHRIS['id']}>"


def watched_printer(db, channel) -> None:
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"


def printer_goes_down(db, channel) -> None:
    """Down at 240 s."""
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)


def held_down_and_new_device(db, channel, api) -> None:
    """Discord unreachable from 241 s: the printer's Down (240 s) and a new plug (300 s) are
    held. The printer is still down."""
    watched_printer(db, channel)
    api.reachable = False
    printer_goes_down(db, channel)
    service(db, api, at(241))
    check(db, channel, 300, TV_HERE, PLUG_HERE)
    service(db, api, at(301))


def test_one_catch_up_lists_each_held_alert_with_its_time(db, discord_on, discord_api):
    held_down_and_new_device(db, discord_on, discord_api)
    discord_api.reachable = True

    catch_up, _ = service(db, discord_api, at(600))

    e = embed(catch_up)
    assert e["title"] == "Outpost could not reach Discord from 12:04 PM to 12:10 PM."
    assert e["description"].splitlines() == [
        "2 alerts were held. Both appeared in chat in Outpost on time.",
        "12:04 PM: Office printer is down. It stopped answering at 12:01 PM.",
        "12:05 PM: A new device joined at 12:05 PM. Maker: TP-Link. It reports itself as "
        "HS103, at 192.168.1.88.",
    ]
    assert open_periods(db) == []
    down, new, catch_up_row, _ = outbox(db)
    assert (down.status, new.status) == ("caught_up", "caught_up")
    assert down.summary_id == new.summary_id == catch_up_row.id


def test_a_device_still_down_gets_its_own_outage_message_after_the_catch_up(
    db, discord_on, discord_api
):
    held_down_and_new_device(db, discord_on, discord_api)
    discord_api.reachable = True

    catch_up, outage = service(db, discord_api, at(600))

    assert embed(catch_up)["title"].startswith("Outpost could not reach Discord")
    assert embed(outage)["title"] == "Office printer is down."
    # The catch-up already notified.
    assert outage["content"] == ""
    *_, row = outbox(db)
    assert (row.kind, row.status) == ("alert", "posted")


def test_the_outage_message_is_edited_when_the_device_comes_back(db, discord_on, discord_api):
    held_down_and_new_device(db, discord_on, discord_api)
    discord_api.reachable = True
    service(db, discord_api, at(600))
    *_, outage_row = outbox(db)

    check(db, discord_on, 900, PRINTER_HERE, TV_HERE, PLUG_HERE)
    [reply] = service(db, discord_api, at(901))

    [(_, message_id, body)] = discord_api.edited
    assert message_id == outage_row.discord_message_id
    assert embed(body)["title"] == "Office printer is back up."
    assert reply["message_reference"]["message_id"] == outage_row.discord_message_id


def test_a_device_back_up_before_discord_returns_gets_no_outage_message(
    db, discord_on, discord_api
):
    held_down_and_new_device(db, discord_on, discord_api)
    check(db, discord_on, 420, PRINTER_HERE, TV_HERE, PLUG_HERE)
    service(db, discord_api, at(421))
    discord_api.reachable = True

    [catch_up] = service(db, discord_api, at(600))

    assert "3 alerts were held." in embed(catch_up)["description"]


def test_the_catch_up_mentions_when_a_listed_alert_is_of_a_mentioned_kind(
    db, discord_on, discord_api
):
    held_down_and_new_device(db, discord_on, discord_api)
    discord_api.reachable = True

    catch_up, _ = service(db, discord_api, at(600))

    assert catch_up["content"] == MENTION
    assert catch_up["allowed_mentions"] == {"parse": [], "users": [CHRIS["id"]]}


def test_the_catch_up_does_not_mention_when_no_listed_kind_is_mentioned(
    db, discord_on, discord_api
):
    configure(db, discord_mentions={"down": False, "new_devices": False})
    held_down_and_new_device(db, discord_on, discord_api)
    discord_api.reachable = True

    catch_up, _ = service(db, discord_api, at(600))

    assert catch_up["content"] == ""
    assert catch_up["allowed_mentions"] == {"parse": []}


def test_a_catch_up_in_quiet_hours_has_no_notification_and_no_mention(db, discord_on, discord_api):
    held_down_and_new_device(db, discord_on, discord_api)
    # T0 is 12:00 UTC; Discord returns at 12:10, inside these quiet hours.
    configure(db, quiet_hours={"start": "12:08:00", "end": "13:00:00"})
    discord_api.reachable = True

    catch_up, _ = service(db, discord_api, at(600))

    assert catch_up["content"] == ""
    assert catch_up["flags"] == SUPPRESS_NOTIFICATIONS


def test_the_period_is_recorded_in_activity(db, discord_on, discord_api):
    held_down_and_new_device(db, discord_on, discord_api)
    discord_api.reachable = True

    service(db, discord_api, at(600))

    [entry] = db.scalars(select(Activity).where(Activity.kind == "discord_unreachable"))
    assert entry.at == at(241)
    assert entry.source == "monitor"
    assert entry.detail == (
        "Discord could not be reached for 6 minutes, until 12:10 PM. 2 alerts were held. "
        "Both appeared in chat here on time."
    )
