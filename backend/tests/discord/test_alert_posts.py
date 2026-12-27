"""AC2: with Discord connected and on, each kind of sent alert is posted once to the chosen
channel, with the content of R11 to R13 and an Open in Outpost link (R10)."""

import httpx
from sqlalchemy.orm import sessionmaker

from app.discord.actions import REVIEW_POINTER
from app.discord.bot import deliver_pending
from app.discord.models import DiscordConnection
from tests.network.conftest import at, check, configure, device_for, host

from .conftest import NETWORK, WEB_URL, deliver, embed, link, outbox, words

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother", "BRN008077")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG = "50:c7:bf:88:88:88"
PLUG_HERE = host(PLUG, "192.168.1.88", "TP-Link", "HS103")
PHONE = "da:a1:19:5e:5e:5e"  # a private (locally administered) hardware address
PHONE_HERE = host(PHONE, "192.168.1.94", None, None)


def watched_printer(db, channel) -> None:
    """Office printer, watched, answering from 0 s (the first scan)."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.review_state = "Office printer", "kept"
    printer.watched, printer.state = True, "up"


def printer_goes_down(db, channel, base: int = 0) -> None:
    """Misses from base+60 s; Down at base+240 s."""
    for second in (60, 120, 180, 240):
        check(db, channel, base + second, TV_HERE)


def test_a_down_alert_is_posted_once_to_the_chosen_channel(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)

    [body] = deliver(db, discord_api, at(241))
    assert deliver(db, discord_api, at(243)) == []

    [(channel_id, _)] = discord_api.posted
    assert channel_id == NETWORK
    e = embed(body)
    assert e["title"] == "Office printer is down."
    # R11: when it stopped answering, how long ago (Discord keeps counting), and its week.
    assert e["description"] == (
        f"It stopped answering at 12:01 PM, <t:{int(at(60).timestamp())}:R>."
    )
    assert e["footer"] == {"text": "It has been down once in the last 7 days."}
    # R13: the device in the web interface.
    assert link(body) == f"{WEB_URL}/devices/{device_for(db, PRINTER).id}"
    [row] = outbox(db)
    assert (row.kind, row.status, row.posted_at) == ("alert", "posted", at(241))
    assert row.discord_message_id is not None


def test_a_down_alert_counts_the_devices_outages_in_the_last_7_days(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    for base in (0, 600, 1200):
        printer_goes_down(db, discord_on, base)
        check(db, discord_on, base + 300, PRINTER_HERE, TV_HERE)

    bodies = deliver(db, discord_api, at(1600))

    downs = [b for b in bodies if embed(b)["title"] == "Office printer is down."]
    assert [embed(b)["footer"]["text"] for b in downs] == [
        "It has been down 3 times in the last 7 days."
    ] * 3


def test_an_up_alert_says_how_long_the_device_was_down(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)
    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)

    down, up = deliver(db, discord_api, at(1021))

    assert embed(up)["title"] == "Office printer is back up."
    assert embed(up)["description"] == "It was down for 16 minutes, from 12:01 PM to 12:17 PM."
    assert link(up) == link(down)


def test_a_new_device_alert_gives_maker_name_address_and_first_seen(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE)
    check(db, discord_on, 60, TV_HERE, PLUG_HERE)

    [body] = deliver(db, discord_api, at(61))

    e = embed(body)
    assert e["title"] == "A new device joined."
    assert [(f["name"], f["value"]) for f in e["fields"]] == [
        ("Maker", "TP-Link"),
        ("Reports itself as", "HS103"),
        ("IP address", "192.168.1.88"),
        ("Hardware address", PLUG),
        ("First seen", "Today, 12:01 PM"),
    ]
    # Merging is not offered in Discord; the alert points to Review (PRD-0002 R31).
    assert e["footer"] == {"text": REVIEW_POINTER}
    assert link(body) == f"{WEB_URL}/devices/{device_for(db, PLUG).id}"


def test_a_new_device_alert_says_when_the_hardware_address_is_private(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE)
    check(db, discord_on, 60, TV_HERE, PHONE_HERE)

    [body] = deliver(db, discord_api, at(61))

    fields = {f["name"]: f["value"] for f in embed(body)["fields"]}
    assert (fields["Maker"], fields["Reports itself as"]) == ("Unknown", "Unknown")
    assert "private hardware address" in embed(body)["footer"]["text"]


def test_a_not_recognized_rejoin_alert_is_posted(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE)
    check(db, discord_on, 60, TV_HERE, PLUG_HERE)
    device_for(db, PLUG).review_state = "not_recognized"
    check(db, discord_on, 120, TV_HERE)
    deliver(db, discord_api, at(121))

    check(db, discord_on, 420, TV_HERE, PLUG_HERE)  # back after 6 minutes away

    [body] = deliver(db, discord_api, at(421))
    assert embed(body)["title"] == "Unnamed device rejoined."
    assert "a device you marked Not recognized, rejoined at 192.168.1.88" in words(body)
    assert link(body) == f"{WEB_URL}/devices/{device_for(db, PLUG).id}"


def test_the_combined_repeated_outage_alert_is_posted(db, discord_on, discord_api):
    configure(db, watch_new_devices=True)
    check(db, discord_on, 0, PRINTER_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.down_after_minutes = "Office printer", 1
    for base in (0, 120, 240):
        check(db, discord_on, base + 30)
        check(db, discord_on, base + 90)
        check(db, discord_on, base + 120, PRINTER_HERE)
    check(db, discord_on, 390)
    check(db, discord_on, 450)

    bodies = deliver(db, discord_api, at(451))

    assert len(bodies) == 7  # three Down, three Up, one combined
    combined = bodies[-1]
    assert embed(combined)["title"] == "Office printer keeps going down."
    assert "has gone down 4 times in the last 60 minutes" in embed(combined)["description"]


def test_an_alert_that_was_not_sent_is_not_posted(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    device_for(db, PRINTER).muted_until = at(3600)

    printer_goes_down(db, discord_on)

    assert outbox(db) == []
    assert deliver(db, discord_api, at(241)) == []


def test_delivery_records_the_last_message_on_the_connection(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)

    deliver(db, discord_api, at(242))

    connection = db.query(DiscordConnection).one()
    assert connection.last_delivered_at == at(242)


def test_a_message_discord_refuses_is_recorded_as_not_posted(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)
    discord_api.post_answers.append(httpx.Response(403, json={"message": "Missing Access"}))

    assert deliver(db, discord_api, at(241)) == []

    [row] = outbox(db)
    assert (row.status, row.note) == ("failed", "Not posted: Discord answered 403.")


def test_the_service_waits_out_a_429_and_then_posts(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)
    discord_api.post_answers.append(
        httpx.Response(429, json={"message": "You are being rate limited.", "retry_after": 1.5})
    )
    waits: list[float] = []
    sessions = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")

    handled = deliver_pending(sessions, discord_api.client, lambda: at(241), waits.append)

    assert (handled, waits, len(discord_api.posted)) == (1, [1.5], 1)
    [row] = outbox(db)
    assert row.status == "posted"


def test_the_service_holds_messages_while_discord_does_not_answer(db, discord_on, discord_api):
    # Work order C (R47): the message is held for the catch-up, not dropped.
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)
    discord_api.reachable = False
    sessions = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")

    handled = deliver_pending(sessions, discord_api.client, lambda: at(241), lambda _: None)

    assert handled == 0
    [row] = outbox(db)
    assert row.status == "held"
