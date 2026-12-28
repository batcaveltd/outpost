"""AC4: a 429 delays a post or an edit by the time Discord states, without opening an
unreachable period; an edit of a message deleted in Discord changes no alert, device or
Activity entry (R51)."""

import httpx
from sqlalchemy import select

from app.discord.outbox import EDIT_GONE
from app.network.models import Activity, Alert, Device
from tests.network.conftest import at, check, device_for, host

from .conftest import open_periods, outbox, service

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")


def rate_limited(seconds: float) -> httpx.Response:
    return httpx.Response(
        429, json={"message": "You are being rate limited.", "retry_after": seconds}
    )


def printer_goes_down(db, channel) -> None:
    """Office printer, watched; Down at 240 s."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)


def test_a_429_on_a_post_waits_the_stated_time_and_then_posts(db, discord_on, discord_api):
    printer_goes_down(db, discord_on)
    discord_api.post_answers.append(rate_limited(2.5))
    waits: list[float] = []

    posted = service(db, discord_api, at(241), waits)

    assert (waits, len(posted)) == ([2.5], 1)
    assert open_periods(db) == []
    [row] = outbox(db)
    assert row.status == "posted"


def test_a_429_on_an_edit_waits_the_stated_time_and_then_edits(db, discord_on, discord_api):
    printer_goes_down(db, discord_on)
    service(db, discord_api, at(241))
    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)
    discord_api.edit_answers.append(rate_limited(4))
    waits: list[float] = []

    service(db, discord_api, at(1021), waits)

    assert waits == [4.0]
    assert len(discord_api.edited) == 1
    assert open_periods(db) == []


def test_an_edit_of_a_deleted_message_changes_nothing_in_outpost(db, discord_on, discord_api):
    printer_goes_down(db, discord_on)
    service(db, discord_api, at(241))
    [down] = outbox(db)
    assert down.discord_message_id is not None
    discord_api.deleted.add(down.discord_message_id)
    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)
    db.flush()

    def snapshot() -> tuple[object, ...]:
        db.expire_all()
        activity = [
            (a.id, a.kind, a.detail, a.before, a.after) for a in db.scalars(select(Activity))
        ]
        alerts = [
            (a.id, a.sent_at, a.reason_not_sent, a.false_alarm_at)
            for a in db.scalars(select(Alert))
        ]
        devices = [(d.id, d.state, d.name, d.muted_until) for d in db.scalars(select(Device))]
        return sorted(activity, key=str), sorted(alerts, key=str), sorted(devices, key=str)

    before = snapshot()

    service(db, discord_api, at(1021))

    assert snapshot() == before
    assert discord_api.edited == []
    down = outbox(db)[0]
    assert (down.status, down.edit_pending, down.note) == ("posted", False, EDIT_GONE)
    assert open_periods(db) == []
