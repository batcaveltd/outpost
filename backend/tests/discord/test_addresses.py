"""AC5: with Show IP and hardware addresses off, no message rendered for Discord holds an IP
or hardware address (R17)."""

import re

from app.discord.render import hide_addresses
from app.network.monitor import note_heartbeat
from tests.network.conftest import at, check, configure, device_for, host

from .conftest import deliver, embed, words

PLUG = "50:c7:bf:88:88:88"
PLUG_HERE = host(PLUG, "192.168.1.88", "TP-Link", "HS103")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
IP = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")
HARDWARE = re.compile(r"\b([0-9a-f]{2}[:-]){5}[0-9a-f]{2}\b", re.IGNORECASE)


def every_kind_with_an_address(db, channel) -> None:
    """A new device, its rejoin after being marked Not recognized, and a restart summary
    that names the address a device joined at."""
    check(db, channel, 0, TV_HERE)
    check(db, channel, 60, TV_HERE, PLUG_HERE)
    device_for(db, PLUG).review_state = "not_recognized"
    check(db, channel, 120, TV_HERE)
    check(db, channel, 420, TV_HERE, PLUG_HERE)
    note_heartbeat(db, at(1500))
    check(db, channel, 1500, TV_HERE, PLUG_HERE, host("a4:cf:12:4f:2a:90", "192.168.1.83"))


def test_with_addresses_off_no_message_holds_an_ip_or_hardware_address(db, discord_on, discord_api):
    configure(db, discord_show_addresses=False)
    every_kind_with_an_address(db, discord_on)

    bodies = deliver(db, discord_api, at(1501))

    titles = [embed(b)["title"] for b in bodies]
    assert "A new device joined." in titles
    assert "Unnamed device rejoined." in titles
    assert "The monitor was off." in titles
    for body in bodies:
        text = words(body)
        assert not IP.search(text), text
        assert not HARDWARE.search(text), text


def test_with_addresses_off_a_new_device_alert_names_the_device_and_maker_only(
    db, discord_on, discord_api
):
    configure(db, discord_show_addresses=False)
    check(db, discord_on, 0, TV_HERE)
    check(db, discord_on, 60, TV_HERE, PLUG_HERE)

    [body] = deliver(db, discord_api, at(61))

    assert [f["name"] for f in embed(body)["fields"]] == [
        "Maker",
        "Reports itself as",
        "First seen",
    ]


def test_with_addresses_on_the_same_messages_show_them(db, discord_on, discord_api):
    every_kind_with_an_address(db, discord_on)

    text = "\n".join(words(b) for b in deliver(db, discord_api, at(1501)))

    assert "192.168.1.88" in text
    assert PLUG in text


def test_the_setting_applies_when_the_message_is_posted(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE)
    check(db, discord_on, 60, TV_HERE, PLUG_HERE)

    configure(db, discord_show_addresses=False)

    [body] = deliver(db, discord_api, at(61))
    assert not IP.search(words(body))


def test_hiding_reads_naturally_in_text_written_for_chat():
    rejoined = "Unnamed device, a device you marked Not recognized, rejoined"
    assert hide_addresses(f"{rejoined} at 192.168.1.112 at 12:05 PM.") == f"{rejoined} at 12:05 PM."
    assert hide_addresses("Its address is 50:C7:BF:88:88:88.") == "Its address is a hidden address."
