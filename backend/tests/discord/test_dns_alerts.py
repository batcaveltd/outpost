"""Alerts about the DNS check in the channel (PRD-0003 R25, R26, R29, R30)."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app.discord.daily_summary import build
from app.network.alerts import AlertRules
from app.network.dns_check import record_result
from app.network.dns_query import DnsResult
from app.network.dns_state import dns_state
from app.network.integrations import DnsConfig, DnsSave, save_dns
from app.network.models import Activity
from app.network.settings import read_settings
from tests.network.conftest import at, configure

from .conftest import WEB_URL, buttons, embed, link, press, private_text, service, updated

CONFIG = DnsConfig(server="192.168.1.53")
OK = DnsResult(4, 18)
SILENT = DnsResult(None, None)


@pytest.fixture
def dns(db, discord_on):
    save_dns(db, DnsSave(enabled=True, config=CONFIG), at(0))

    def run(seconds: float, result: DnsResult) -> None:
        rules = AlertRules(settings=read_settings(db).values, notifier=discord_on.notifier)
        record_result(db, CONFIG, result, rules, at(seconds), at(seconds))

    return run


@pytest.fixture
def failing(db, dns, discord_api):
    """The posted message of a failure that began at 60 s and counted at 180 s."""
    for second in (60, 120, 180):
        dns(second, SILENT)
    [body] = service(db, discord_api, at(181))
    return body


def test_a_failing_alert_mentions_as_a_down_alert_and_opens_overview(failing):
    assert embed(failing)["title"] == "DNS is not answering."
    assert buttons(failing) == ["Mute 1 hour", "False alarm", "Open in Outpost"]
    assert link(failing) == f"{WEB_URL}/"
    assert failing["content"] == "<@411>"


def test_mentions_for_down_alerts_cover_it(db, dns, discord_api):
    configure(
        db,
        discord_mentions={"down": False, "new_devices": True, "up": True, "daily_summary": False},
    )
    for second in (60, 120, 180):
        dns(second, SILENT)
    dns(240, OK)

    failed, worked = service(db, discord_api, at(241))
    assert (failed["content"], worked["content"]) == ("", "<@411>")


def test_when_it_works_again_the_message_is_edited_and_replied_to(db, dns, failing, discord_api):
    dns(240, OK)
    [reply] = service(db, discord_api, at(241))

    assert embed(reply)["title"] == "DNS is working again."
    assert "message_reference" in reply
    edited = discord_api.edited[-1][2]
    assert embed(edited)["title"] == "This DNS problem is over."
    assert "from 12:01 PM to 12:04 PM, for 3 minutes." in embed(edited)["description"]
    assert buttons(edited) == ["False alarm", "Open in Outpost"]


def test_mute_and_unmute_from_the_message(db, failing):
    muted = updated(press(db, failing, "Mute 1 hour", at(200)))
    assert dns_state(db).muted_until == at(200 + 3600)
    assert buttons(muted) == ["Unmute", "False alarm", "Open in Outpost"]

    press(db, muted, "Unmute", at(210))
    assert dns_state(db).muted_until is None
    kinds = db.scalars(select(Activity.source).where(Activity.kind == "dns_muted")).all()
    assert kinds == ["discord", "discord"]


def test_a_false_alarm_is_marked_once(db, failing):
    marked = updated(press(db, failing, "False alarm", at(200)))
    assert buttons(marked) == ["Mute 1 hour", "Open in Outpost"]

    assert "already marked" in private_text(press(db, failing, "False alarm", at(210)))


def test_someone_else_cannot_mute_it(db, failing):
    from .conftest import SAM

    assert "Only the owner" in private_text(press(db, failing, "Mute 1 hour", at(200), user=SAM))
    assert dns_state(db).muted_until is None


def test_one_still_failing_after_discord_was_out_gets_its_own_message(db, dns, discord_api):
    discord_api.reachable = False
    for second in (60, 120, 180):
        dns(second, SILENT)
    service(db, discord_api, at(181))
    discord_api.reachable = True

    bodies = service(db, discord_api, at(300))

    assert [embed(b)["title"] for b in bodies][-1] == "DNS is not answering."
    assert "DNS is not answering" in embed(bodies[0])["description"]


def test_the_daily_summary_lists_the_failures_of_the_day(db, dns):
    for second in (60, 120, 180):
        dns(second, SILENT)
    dns(600, OK)
    now = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)

    built = build(db, date(2026, 12, 1), now)

    assert dict(built.fields)["DNS"] == "DNS is not answering, 12:01 PM to 12:10 PM, 9 minutes"
    assert "DNS is not answering, 12:01 PM to 12:10 PM, 9 minutes." in built.text


def test_the_daily_summary_says_nothing_about_dns_on_a_day_without_a_failure(db, dns):
    dns(60, OK)

    built = build(db, date(2026, 12, 1), datetime(2026, 12, 2, 8, 0, tzinfo=UTC))

    assert "DNS" not in built.text and "all quiet" in built.title
