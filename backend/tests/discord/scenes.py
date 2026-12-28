"""Alerts posted to the channel, for the tests of their buttons (PLAN-0002 work order D).

Each scene runs scripted checks from `T0` and posts what they queue, then returns the posted
message body. Times are seconds after `T0` (12:00 PM UTC)."""

from sqlalchemy.orm import Session

from tests.network.conftest import Channel, at, check, device_for, host

from .conftest import DiscordApi, deliver

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother", "BRN008077")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG = "50:c7:bf:88:88:88"
PLUG_HERE = host(PLUG, "192.168.1.88", "TP-Link", "HS103")


def printer_down(db: Session, channel: Channel, api: DiscordApi) -> dict[str, object]:
    """Office printer, watched; misses from 60 s, Down at 240 s, posted at 241 s."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.review_state = "Office printer", "kept"
    printer.watched, printer.state = True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    [body] = deliver(db, api, at(241))
    return body


def plug_joins(db: Session, channel: Channel, api: DiscordApi) -> dict[str, object]:
    """The TP-Link plug joins at 60 s; its new-device alert is posted at 61 s."""
    check(db, channel, 0, TV_HERE)
    check(db, channel, 60, TV_HERE, PLUG_HERE)
    [body] = deliver(db, api, at(61))
    return body


def plug_rejoins(db: Session, channel: Channel, api: DiscordApi) -> dict[str, object]:
    """The plug, marked Not recognized, leaves at 120 s and is back at 420 s."""
    plug_joins(db, channel, api)
    device_for(db, PLUG).review_state = "not_recognized"
    check(db, channel, 120, TV_HERE)
    deliver(db, api, at(121))
    check(db, channel, 420, TV_HERE, PLUG_HERE)
    [body] = deliver(db, api, at(421))
    return body
