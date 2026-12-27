"""AC3: with Discord not connected or its switch off, no Discord message is queued, and chat
and ntfy get the alert exactly as before (R7, R9)."""

from app.discord.connection import disconnect
from app.discord.models import DiscordConnection
from app.network.monitor import note_heartbeat
from tests.network.conftest import T0, TOPIC, at, chat, check, configure, device_for, host

from .conftest import connect_in_db, deliver, outbox

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")


def everything_alerts(db, channel) -> None:
    """A Down, an Up, a new device, a restart summary and a No data period."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    check(db, channel, 300, PRINTER_HERE, TV_HERE, PLUG_HERE)
    note_heartbeat(db, at(1500))
    check(db, channel, 1500, PRINTER_HERE, TV_HERE, PLUG_HERE)


def test_nothing_is_queued_while_discord_is_not_connected(db, channel):
    everything_alerts(db, channel)

    assert outbox(db) == []
    assert [m.kind for m in chat(db)] == ["alert", "alert", "alert", "summary"]
    assert [title for _, title, _ in channel.posts] == [
        "Office printer is down",
        "A new device joined at 12:05 PM",
        "Office printer is back up",
    ]


def test_nothing_is_queued_before_the_account_is_linked(db, channel, discord_api):
    row = connect_in_db(db, discord_api, T0)
    row.account_id = row.account_name = row.connected_at = None
    db.flush()

    everything_alerts(db, channel)

    assert outbox(db) == []


def test_nothing_is_queued_while_the_discord_switch_is_off(db, discord_on):
    configure(db, discord_alerts=False)

    everything_alerts(db, discord_on)

    assert outbox(db) == []
    assert len(discord_on.posts) == 3


def test_chat_and_ntfy_get_the_same_alerts_with_discord_on(db, discord_on, discord_api):
    everything_alerts(db, discord_on)

    assert [m.kind for m in chat(db)] == ["alert", "alert", "alert", "summary"]
    assert [url for url, _, _ in discord_on.posts] == [TOPIC] * 3
    assert len(deliver(db, discord_api, at(1501))) == 5


def test_a_message_queued_before_disconnecting_is_skipped(db, discord_on, discord_api):
    everything_alerts(db, discord_on)

    disconnect(db)

    assert deliver(db, discord_api, at(1501)) == []
    assert {(r.status, r.note) for r in outbox(db)} == {
        ("skipped", "Not posted: Discord is not connected.")
    }


def test_a_message_queued_before_the_switch_is_turned_off_is_skipped(db, discord_on, discord_api):
    everything_alerts(db, discord_on)

    configure(db, discord_alerts=False)

    assert deliver(db, discord_api, at(1501)) == []
    assert {(r.status, r.note) for r in outbox(db)} == {
        ("skipped", "Not posted: Discord alerts are off in Settings.")
    }


def test_after_disconnecting_nothing_more_is_queued(db, discord_on, discord_api):
    everything_alerts(db, discord_on)
    deliver(db, discord_api, at(1501))
    disconnect(db)
    posted = len(outbox(db))

    check(db, discord_on, 1560, TV_HERE, PLUG_HERE)
    check(db, discord_on, 1800, TV_HERE, PLUG_HERE)

    assert len(outbox(db)) == posted
    assert db.query(DiscordConnection).count() == 0
