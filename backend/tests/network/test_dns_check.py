"""The DNS check's states, alerts and records (PRD-0003 R15 to R30), with scripted answers."""

from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app.network.alerts import AlertRules
from app.network.dns_check import mute_dns, read_dns_card, record_result, run_dns_check
from app.network.dns_query import DnsResult
from app.network.integrations import (
    DnsConfig,
    DnsSave,
    dns_config,
    read_integrations,
    save_dns,
)
from app.network.models import Activity, DnsPeriod
from app.network.monitor import tick
from app.network.notifier import NtfyNotifier
from app.network.settings import read_settings

from .conftest import RecordingScanner, alerts, at, chat, check, configure, device_for, host, scan

SERVER = "192.168.1.53"
PI = "b8:27:eb:00:00:53"
PI_HERE = host(PI, SERVER, "Raspberry Pi")
OK = DnsResult(4, 18)
NO_INTERNET = DnsResult(4, None)
SILENT = DnsResult(None, None)


@pytest.fixture
def dns(channel, db):
    """The check, on for a Pi that Outpost knows, and a way to run one at a given second."""
    check(db, channel, 0, PI_HERE)
    pi = device_for(db, PI)
    pi.name, pi.review_state = "pi", "kept"
    save_dns(db, DnsSave(enabled=True, config=DnsConfig(server=SERVER)), at(0))

    def run(seconds: float, result: DnsResult, notifier=None) -> str | None:
        config = dns_config(db)
        assert config is not None
        rules = AlertRules(
            settings=read_settings(db).values,
            notifier=notifier or channel.notifier,
            observed_at=at(seconds),
        )
        return record_result(db, config, result, rules, at(seconds), at(seconds))

    return run


def dns_alerts(db):
    return [a for a in alerts(db) if a.kind.startswith("dns_") or a.combined_count]


def changes(db) -> list[Activity]:
    db.flush()
    return list(
        db.scalars(select(Activity).where(Activity.kind == "dns_changed").order_by(Activity.at))
    )


def test_it_counts_as_failing_at_the_third_failed_check_in_a_row(dns, db, channel):
    assert dns(60, OK) == "working"
    assert dns(120, SILENT) == "working"
    assert dns(180, SILENT) == "working"
    assert dns_alerts(db) == []

    assert dns(240, SILENT) == "not_answering"

    [alert] = dns_alerts(db)
    assert alert.kind == "dns_failing"
    assert alert.text == (
        "DNS is not answering. It started at 12:02 PM. pi still answers on the network, so its "
        "DNS service has probably stopped."
    )
    assert channel.posts[-1][1] == "DNS is not answering"
    assert chat(db)[-1].text == alert.text


def test_one_check_that_passes_starts_the_count_again(dns, db):
    for second, result in enumerate([SILENT, SILENT, OK, SILENT, SILENT]):
        dns(60 * second + 60, result)

    assert dns_alerts(db) == []


def test_a_server_that_also_left_the_network_is_said_to(dns, db, channel):
    check(db, channel, 60, host("a8:23:fe:70:70:70", "192.168.1.70"))
    for second in (120, 180, 240):
        dns(second, SILENT)

    assert dns_alerts(db)[-1].text.endswith("pi does not answer on the network either.")


def test_failed_checks_count_however_they_failed(dns, db):
    dns(60, SILENT)
    dns(120, NO_INTERNET)

    assert dns(180, NO_INTERNET) == "internet_failing"
    [alert] = dns_alerts(db)
    assert alert.text.startswith("DNS cannot look up internet names. It started at 12:01 PM. The")


def test_it_works_again_at_the_first_check_that_passes(dns, db):
    for second in (60, 120, 180, 240, 300, 360, 420):
        dns(second, NO_INTERNET)

    assert dns(480, OK) == "working"

    assert [a.kind for a in dns_alerts(db)] == ["dns_failing", "dns_working"]
    assert dns_alerts(db)[-1].text == (
        "DNS is working again. It was not working for 7 minutes, from 12:01 PM."
    )
    [period] = db.scalars(select(DnsPeriod))
    assert (period.started_at, period.ended_at) == (at(60), at(480))


def test_a_change_in_the_way_it_fails_is_alerted_and_is_one_failure_in_all(dns, db):
    for second in (60, 120, 180):
        dns(second, NO_INTERNET)
    dns(240, SILENT)
    dns(300, SILENT)
    assert dns(360, SILENT) == "not_answering"
    dns(420, OK)

    assert [a.kind for a in dns_alerts(db)] == ["dns_failing", "dns_failing", "dns_working"]
    assert "It started at 12:04 PM." in dns_alerts(db)[1].text
    assert "not working for 6 minutes, from 12:01 PM" in dns_alerts(db)[2].text
    first, second = db.scalars(select(DnsPeriod).order_by(DnsPeriod.started_at))
    assert (first.ended_at, second.started_at, second.failing_from) == (at(240), at(240), at(60))


def test_failed_checks_from_before_a_gap_are_forgotten(dns, db):
    dns(60, OK)
    dns(120, SILENT)
    dns(180, SILENT)

    assert dns(180 + 3600, SILENT) == "working"
    assert dns_alerts(db) == []


def test_more_failures_than_the_limit_are_combined(dns, db):
    second = 0
    for _ in range(5):
        for _ in range(3):
            second += 60
            dns(second, SILENT)
        second += 60
        dns(second, OK)

    sent = [(a.kind, a.combined_count) for a in dns_alerts(db) if a.sent_at]
    assert sent == [("dns_failing", None), ("dns_working", None)] * 3 + [("repeated", 4)]
    held_back = [a.reason_not_sent for a in dns_alerts(db) if a.reason_not_sent]
    assert len(held_back) == 3 and all("are combined" in reason for reason in held_back)


def test_muted_dns_sends_nothing_and_says_why(dns, db):
    mute_dns(db, 60, at(30), "web")
    for second in (60, 120, 180):
        dns(second, SILENT)

    [alert] = dns_alerts(db)
    assert alert.reason_not_sent == "No alert. Muted until 1:00 PM."


def test_an_alert_ntfy_never_answered_is_sent_late_with_its_time(dns, db, channel):
    """R27: the internet is out, so the alert waits; it goes out before the good news."""

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no internet", request=request)

    offline = NtfyNotifier(httpx.Client(transport=httpx.MockTransport(refuse)))
    for second in (60, 120, 180):
        dns(second, NO_INTERNET, offline)
    [alert] = dns_alerts(db)
    assert alert.channel_note is not None and alert.channel_note.endswith("will try again.")
    before = len(channel.posts)

    run_dns_check(db, lambda *_: OK, lambda: at(600), channel.notifier)

    titles = [title for _, title, _ in channel.posts[before:]]
    assert titles == ["Sent late: DNS cannot look up internet names", "DNS is working again"]
    assert channel.posts[before][2].startswith("12:03 PM: DNS cannot look up")
    assert (alert.channel_posted_at, alert.retry_until) == (at(600), None)


def test_an_alert_refused_by_ntfy_is_not_tried_again(dns, db, channel):
    channel.status = 403
    for second in (60, 120, 180):
        dns(second, NO_INTERNET)

    assert dns_alerts(db)[0].retry_until is None


def test_an_alert_held_for_quiet_hours_waits_with_the_others(dns, db, channel):
    configure(db, quiet_hours={"start": "12:00", "end": "13:00"})
    before = len(channel.posts)
    for second in (60, 120, 180):
        dns(second, SILENT)

    assert dns_alerts(db)[0].held_at == at(180)
    assert len(channel.posts) == before
    check(db, channel, 3600, PI_HERE)
    assert "DNS is not answering" in channel.posts[-1][2]


# --- The monitor ------------------------------------------------------------------------------


def test_the_monitor_asks_the_server_only_while_the_check_is_on(dns, db):
    asked = []

    def probe(server, name):
        asked.append((server, name))
        return OK

    scanner = RecordingScanner(scan(PI_HERE))
    tick(db, scanner, lambda: at(120), probe=probe)
    assert asked == [(SERVER, "example.com")]

    save_dns(db, DnsSave(enabled=False, config=DnsConfig(server=SERVER)), at(150))
    tick(db, scanner, lambda: at(240), probe=probe)
    assert len(asked) == 1


def test_nothing_is_asked_while_the_router_is_silent(dns, db):
    def probe(server, name):
        raise AssertionError("asked during No data")

    tick(db, RecordingScanner(scan(router=False)), lambda: at(120), probe=probe)

    card = read_dns_card(db, at(121))
    assert card is not None and card.state in ("waiting", "no_data")


def test_a_check_that_breaks_leaves_the_device_check_recorded(dns, db):
    def probe(server, name):
        raise RuntimeError("bug")

    assert tick(db, RecordingScanner(scan(PI_HERE)), lambda: at(120), probe=probe) == "checked"
    assert device_for(db, PI).last_seen_at == at(120)


def test_answers_for_settings_that_changed_meanwhile_are_dropped(dns, db):
    def probe(server, name):
        save_dns(db, DnsSave(enabled=True, config=DnsConfig(server="192.168.1.99")), at(121))
        return SILENT

    assert run_dns_check(db, probe, lambda: at(120)) is None
    card = read_dns_card(db, at(130))
    assert card is not None and card.state == "waiting"


def test_turning_it_off_ends_a_failure_without_an_alert(dns, db):
    for second in (60, 120, 180):
        dns(second, SILENT)
    save_dns(db, DnsSave(enabled=False, config=DnsConfig(server=SERVER)), at(200))

    [period] = db.scalars(select(DnsPeriod))
    assert period.ended_at == at(200)
    assert [a.kind for a in dns_alerts(db)] == ["dns_failing"]
    assert read_dns_card(db, at(201)) is None


def test_a_new_alert_threshold_keeps_what_is_known(dns, db):
    dns(60, OK)
    config = DnsConfig(server=SERVER, failed_checks=5)
    save_dns(db, DnsSave(enabled=True, config=config), at(70))

    card = read_dns_card(db, at(71))
    assert card is not None and card.state == "working"


# --- The card, Settings and Activity ----------------------------------------------------------


def test_the_card_says_what_failed_since_when_and_on_what_device(dns, db):
    for second in (60, 120, 180):
        dns(second, NO_INTERNET)

    card = read_dns_card(db, at(200))

    assert card is not None
    assert (card.state, card.failing_since) == ("internet_failing", at(60))
    assert (card.server.milliseconds, card.internet.failing_since) == (4, at(60))
    assert card.device is not None and (card.device.name, card.device.answers) == ("pi", True)


def test_an_old_result_is_shown_as_no_data(dns, db):
    dns(60, OK)

    card = read_dns_card(db, at(60) + timedelta(hours=1))
    assert card is not None and card.state == "no_data"


def test_settings_shows_the_same_state(dns, db):
    assert read_integrations(db).dns.status == "waiting"
    dns(60, OK)
    dns(120, SILENT)
    assert read_integrations(db).dns.status == "working"
    dns(180, SILENT)
    dns(240, SILENT)

    read = read_integrations(db).dns
    assert (read.status, read.failing_since, read.note) == (
        "failing",
        at(120),
        "DNS is not answering.",
    )


def test_overview_has_no_dns_until_it_is_on(confirmed, signed_in):
    url = "/api/v1/network/overview"
    assert signed_in.get(url).json()["dns"] is None

    body = {"enabled": True, "config": {"server": SERVER}}
    assert signed_in.put("/api/v1/network/integrations/dns", json=body).is_success

    assert signed_in.get(url).json()["dns"]["state"] == "waiting"


def test_activity_can_be_filtered_to_dns(dns, db, signed_in):
    for second in (60, 120, 180):
        dns(second, SILENT)
    assert signed_in.post("/api/v1/network/dns/mute", json={"minutes": 60}).is_success

    page = signed_in.get("/api/v1/network/activity?kind=dns").json()

    assert page["dns"] is True
    assert sorted(e["kind"] for e in page["entries"]) == ["dns_changed", "dns_muted"]


def test_a_dns_alert_can_be_marked_a_false_alarm(dns, db, signed_in):
    for second in (60, 120, 180):
        dns(second, SILENT)
    [alert] = dns_alerts(db)

    reply = signed_in.post(f"/api/v1/network/alerts/{alert.id}/false-alarm")

    assert reply.json()["false_alarm_at"] is not None


def test_muting_needs_the_check_to_be_on(confirmed, signed_in):
    assert signed_in.post("/api/v1/network/dns/mute", json={"minutes": 60}).status_code == 409


def test_changes_are_recorded_with_what_they_changed(dns, db):
    for second in (60, 120, 180):
        dns(second, SILENT)
    dns(240, OK)

    failed, worked = changes(db)
    assert (failed.before, failed.after["state"]) == ({"state": None}, "not_answering")
    assert (worked.before, worked.after["state"]) == ({"state": "not_answering"}, "working")
