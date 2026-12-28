"""AC2: when Discord cannot be reached, alerts still reach chat and ntfy on time and are held
for Discord (R47), and one unreachable period is open, which the monitor and Discord routes
report (R50)."""

import httpx
from sqlalchemy import select

from app.chat.models import ChatMessage
from app.discord.models import DiscordUnreachablePeriod
from tests.network.conftest import TOPIC, alerts, at, check, device_for, host

from .conftest import open_periods, outbox, service

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")


def watched_printer(db, channel) -> None:
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"


def printer_goes_down(db, channel) -> None:
    """Down at 240 s."""
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)


def test_an_alert_keeps_its_chat_and_ntfy_outcomes_and_is_held(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    discord_api.reachable = False

    printer_goes_down(db, discord_on)
    assert service(db, discord_api, at(241)) == []

    [alert] = [a for a in alerts(db) if a.kind == "down"]
    assert alert.sent_at == at(240)
    assert db.scalar(select(ChatMessage).where(ChatMessage.alert_id == alert.id)) is not None
    assert alert.channel_posted_at == at(240)
    assert [url for url, _, _ in discord_on.posts] == [TOPIC]
    [row] = outbox(db)
    assert row.status == "held"


def test_one_unreachable_period_opens_at_the_first_failed_call(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    discord_api.reachable = False
    printer_goes_down(db, discord_on)

    service(db, discord_api, at(241))
    service(db, discord_api, at(243))
    service(db, discord_api, at(245))

    [period] = open_periods(db)
    assert period.started_at == at(241)
    assert db.scalars(select(DiscordUnreachablePeriod)).all() == [period]
    [row] = outbox(db)
    assert row.unreachable_period_id == period.id


def test_an_alert_queued_while_the_period_is_open_is_held_at_once(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    discord_api.reachable = False
    printer_goes_down(db, discord_on)
    service(db, discord_api, at(241))

    check(db, discord_on, 300, TV_HERE, PLUG_HERE)

    down, new = outbox(db)
    assert (new.status, new.unreachable_period_id) == ("held", open_periods(db)[0].id)
    assert down.status == "held"


def test_a_5xx_answer_is_unreachable(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    printer_goes_down(db, discord_on)
    discord_api.post_answers.append(httpx.Response(503, json={"message": "Service Unavailable"}))

    service(db, discord_api, at(241))

    assert len(open_periods(db)) == 1
    [row] = outbox(db)
    assert row.status == "held"


def test_nothing_is_posted_while_the_probe_gets_no_answer(db, discord_on, discord_api):
    watched_printer(db, discord_on)
    discord_api.reachable = False
    printer_goes_down(db, discord_on)
    service(db, discord_api, at(241))
    probes = len(discord_api.requests)

    service(db, discord_api, at(243))

    # One probe; no post was tried.
    assert [r.url.path for r in discord_api.requests[probes:]] == ["/api/v10/users/@me/guilds"]
    assert len(open_periods(db)) == 1


def test_the_monitor_and_discord_routes_say_since_when(db, discord_on, discord_api, signed_in):
    watched_printer(db, discord_on)
    discord_api.reachable = False
    printer_goes_down(db, discord_on)
    service(db, discord_api, at(241))
    db.commit()

    monitor = signed_in.get("/api/v1/network/monitor").json()
    discord = signed_in.get("/api/v1/network/discord").json()

    assert monitor["discord_unreachable_since"] == "2026-12-01T12:04:01Z"
    assert discord["unreachable_since"] == "2026-12-01T12:04:01Z"


def test_the_routes_say_nothing_while_discord_can_be_reached(db, discord_on, signed_in):
    db.commit()

    assert signed_in.get("/api/v1/network/monitor").json()["discord_unreachable_since"] is None
    assert signed_in.get("/api/v1/network/discord").json()["unreachable_since"] is None
