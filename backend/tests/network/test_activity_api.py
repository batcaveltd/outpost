"""AC6: Activity lists entries newest first, filters by kind and device, shows each change's
source and each alert's send time and delay or the reason none was sent, and marks an alert a
false alarm (R56–R59)."""

from uuid import uuid4

import httpx
import pytest

from app.network.checks import run_check
from app.network.models import Alert
from app.network.monitor import note_heartbeat
from tests.discord.conftest import DiscordApi, connect_in_db, service

from .conftest import alerts, at, check, configure, device_for, host, scan

URL = "/api/v1/network/activity"
PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV = "a8:23:fe:70:70:70"
TV_HERE = host(TV, "192.168.1.70", "LG")
ESP = host("a4:cf:12:4f:2a:90", "192.168.1.83", "Espressif", "esp-4f2a")


@pytest.fixture
def history(confirmed, channel, signed_in):
    """First scan at 0 s; the printer is watched and goes Down at 240 s (scan began at 230 s);
    the TV goes Away at 60 s; a new device joins at 300 s; the monitor is off 300 s to 1500 s."""
    check(confirmed, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(confirmed, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    device_for(confirmed, TV).name = "Living room TV"
    for second in (60, 120, 180):
        check(confirmed, channel, second)
    run_check(confirmed, scan(), at(240), started_at=at(230), notifier=channel.notifier)
    check(confirmed, channel, 300, ESP)
    note_heartbeat(confirmed, at(1500))
    check(confirmed, channel, 1500, ESP)
    confirmed.commit()
    return confirmed


def entries(client, **params) -> list[dict]:
    response = client.get(URL, params=params)
    assert response.status_code == 200, response.text
    return response.json()["entries"]


def test_entries_are_listed_newest_first(history, signed_in):
    found = entries(signed_in)

    times = [e["at"] for e in found]
    assert times == sorted(times, reverse=True)
    assert found[0]["kind"] == "no_data"
    assert found[-1]["kind"] == "device_new"


def test_entries_filter_by_kind(history, signed_in):
    assert {e["kind"] for e in entries(signed_in, kind="state")} == {"state_changed"}
    assert {e["kind"] for e in entries(signed_in, kind="new")} == {"device_new"}
    assert {e["kind"] for e in entries(signed_in, kind="monitor")} == {"no_data"}
    assert entries(signed_in, kind="changes") == []


def test_entries_filter_by_device(history, signed_in):
    printer = device_for(history, PRINTER)

    found = entries(signed_in, device=str(printer.id))

    assert {e["device_name"] for e in found} == {"Office printer"}
    assert [e["kind"] for e in found] == ["state_changed", "device_new"]


def test_a_change_shows_whether_it_came_from_the_web(history, signed_in):
    printer = device_for(history, PRINTER)
    response = signed_in.patch(
        f"/api/v1/network/devices/{printer.id}", json={"down_after_minutes": 10}
    )
    assert response.status_code == 200

    [change] = entries(signed_in, kind="changes")

    assert (change["kind"], change["source"]) == ("device_changed", "web")
    assert (change["before"], change["after"]) == (
        {"down_after_minutes": None},
        {"down_after_minutes": 10},
    )
    assert (change["alert"], change["no_alert"]) == (None, "No alert")


def test_a_sent_alert_shows_its_send_time_and_delay(history, signed_in):
    down = next(e for e in entries(signed_in, kind="state") if e["after"]["state"] == "down")

    assert down["detail"] == "Stopped answering. Counted as down at 12:04 PM, after 3 minutes."
    alert = down["alert"]
    assert alert["changed_at"] == "2026-12-01T12:03:50Z"  # when the scan began
    assert alert["sent_at"] == "2026-12-01T12:04:00Z"
    assert alert["delay_seconds"] == 10
    assert alert["reason_not_sent"] is None
    assert alert["false_alarm_at"] is None


def test_an_entry_without_an_alert_says_why(history, signed_in):
    found = entries(signed_in)

    away = next(e for e in found if e["kind"] == "state_changed" and e["after"]["state"] == "away")
    assert (away["alert"], away["no_alert"]) == (None, "No alert. Not watched.")
    router = found[-1]  # the oldest entry: the router, found by the first scan
    assert router["kind"] == "device_new"
    assert router["alert"]["reason_not_sent"] == "No alert. Found by the first scan."
    off = next(e for e in found if e["kind"] == "no_data")
    assert off["summary_at"] == "2026-12-01T12:25:00Z"
    assert (off["alert"], off["no_alert"]) == (None, None)


def test_a_new_device_alert_counts_its_delay_from_when_it_joined(history, signed_in):
    new = next(e for e in entries(signed_in, kind="new") if e["alert"]["sent_at"] is not None)

    assert new["alert"]["changed_at"] == "2026-12-01T12:05:00Z"
    assert new["alert"]["delay_seconds"] == 0


def test_the_page_states_the_total_and_whether_there_is_more(history, signed_in):
    response = signed_in.get(URL, params={"limit": 2})

    body = response.json()
    assert len(body["entries"]) == 2
    assert body["has_more"] is True
    assert body["total"] == len(entries(signed_in, limit=200))


def test_an_unknown_kind_is_rejected(signed_in):
    assert signed_in.get(URL, params={"kind": "everything"}).status_code == 422


def test_an_unknown_device_is_not_found(signed_in, confirmed):
    response = signed_in.get(URL, params={"device": str(uuid4())})

    assert response.status_code == 404


def test_activity_needs_a_session(client):
    assert client.get(URL).status_code == 401


# --- False alarm ---------------------------------------------------------------------------


def false_alarm_url(alert_id) -> str:
    return f"/api/v1/network/alerts/{alert_id}/false-alarm"


def test_an_alert_can_be_marked_a_false_alarm(history, signed_in):
    down = next(a for a in alerts(history) if a.kind == "down")

    response = signed_in.post(false_alarm_url(down.id))

    assert response.status_code == 200
    marked = response.json()["false_alarm_at"]
    assert marked is not None
    again = signed_in.post(false_alarm_url(down.id))
    assert again.json()["false_alarm_at"] == marked
    shown = next(e for e in entries(signed_in) if e["alert"] and e["alert"]["id"] == str(down.id))
    assert shown["alert"]["false_alarm_at"] == marked


def test_an_alert_that_was_not_sent_cannot_be_a_false_alarm(history, signed_in):
    held = next(a for a in alerts(history) if a.sent_at is None)

    response = signed_in.post(false_alarm_url(held.id))

    assert response.status_code == 409
    history.expire_all()
    assert history.get_one(Alert, held.id).false_alarm_at is None


def test_an_unknown_alert_is_not_found(signed_in):
    assert signed_in.post(false_alarm_url(uuid4())).status_code == 404


def test_a_false_alarm_needs_a_session(client):
    assert client.post(false_alarm_url(uuid4())).status_code == 401


# --- What happened to each alert in Discord (PRD-0002 R53) --------------------------------


def printer_down_with_discord(db, channel) -> DiscordApi:
    """Discord connected; the watched printer goes Down at 240 s and its alert is queued."""
    api = DiscordApi()
    connect_in_db(db, api, at(0))
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    return api


def discord_of_down(client) -> dict:
    [entry] = [e for e in entries(client, kind="state") if (e["alert"] or {}).get("kind") == "down"]
    return entry["alert"]["discord"]


def test_an_alert_posted_to_discord_says_when_and_whether_it_mentioned(
    confirmed, channel, signed_in
):
    api = printer_down_with_discord(confirmed, channel)
    service(confirmed, api, at(242))
    confirmed.commit()

    outcome = discord_of_down(signed_in)

    assert (outcome["status"], outcome["posted_at"]) == ("posted", "2026-12-01T12:04:02Z")
    assert (outcome["mentioned"], outcome["silent"], outcome["note"]) == (True, False, None)


def test_an_alert_posted_in_quiet_hours_says_it_had_no_notification(confirmed, channel, signed_in):
    configure(confirmed, quiet_hours={"start": "11:00:00", "end": "13:00:00"})
    api = printer_down_with_discord(confirmed, channel)
    service(confirmed, api, at(241))
    confirmed.commit()

    outcome = discord_of_down(signed_in)

    assert (outcome["status"], outcome["silent"], outcome["mentioned"]) == ("posted", True, False)


def test_an_alert_held_for_discord_says_so(confirmed, channel, signed_in):
    api = printer_down_with_discord(confirmed, channel)
    api.reachable = False
    service(confirmed, api, at(241))
    confirmed.commit()

    outcome = discord_of_down(signed_in)

    assert (outcome["status"], outcome["posted_at"]) == ("held", None)


def test_an_alert_listed_in_a_catch_up_says_when_that_was_posted(confirmed, channel, signed_in):
    api = printer_down_with_discord(confirmed, channel)
    api.reachable = False
    service(confirmed, api, at(241))
    api.reachable = True
    service(confirmed, api, at(600))
    confirmed.commit()

    outcome = discord_of_down(signed_in)

    assert (outcome["status"], outcome["posted_at"]) == ("caught_up", "2026-12-01T12:10:00Z")


def test_an_alert_discord_refused_says_why_it_was_not_posted(confirmed, channel, signed_in):
    api = printer_down_with_discord(confirmed, channel)
    api.post_answers.append(httpx.Response(403, json={"message": "Missing Access"}))
    service(confirmed, api, at(241))
    confirmed.commit()

    outcome = discord_of_down(signed_in)

    assert outcome["status"] == "not_posted"
    assert outcome["note"] == "Not posted: Discord answered 403."


def test_an_alert_without_discord_has_no_discord_outcome(history, signed_in):
    assert all(e["alert"]["discord"] is None for e in entries(signed_in) if e["alert"])
