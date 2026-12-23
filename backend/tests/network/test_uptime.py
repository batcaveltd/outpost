"""AC2: uptime per window leaves No data out, reports minutes down and outages, and is absent
for devices that are not watched; the 7-day timeline and the outage list (R16, R17, R18)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.network.checks import run_check
from app.network.devices import read_device
from app.network.uptime import Period, Segment, merge, outages, timeline, uptime

from .conftest import T0, configure, device_for, host, scan

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV = "a8:23:fe:70:70:70"
TV_HERE = host(TV, "192.168.1.70", "LG")


def m(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def d(days: float) -> datetime:
    return T0 - timedelta(days=days)


# --- The arithmetic, with explicit periods ---------------------------------------------------


def test_no_data_minutes_are_left_out_of_uptime_and_reported():
    periods = [Period("up", m(0), m(60)), Period("down", m(60), m(90)), Period("up", m(90), None)]
    no_data = merge([(m(70), m(80))])

    result = uptime(periods, no_data, m(120), "24h")

    # Up 60 + 30 minutes; Down 30 minutes less the 10 that were No data.
    assert result.minutes_down == 20
    assert result.minutes_no_data == 10
    assert result.outages == 1
    assert result.percent == round(100 * 90 / 110, 2)


def test_a_device_up_through_a_no_data_period_has_full_uptime():
    periods = [Period("up", m(0), None)]

    result = uptime(periods, merge([(m(10), m(40))]), m(60), "24h")

    assert result.percent == 100.0
    assert result.minutes_no_data == 30
    assert (result.minutes_down, result.outages) == (0, 0)


def test_overlapping_no_data_periods_are_counted_once():
    periods = [Period("up", m(0), None)]
    no_data = merge([(m(10), m(30)), (m(20), m(40))])  # monitor off, then router silent

    assert uptime(periods, no_data, m(60), "24h").minutes_no_data == 30


def test_each_window_counts_only_the_outages_inside_it():
    periods = [
        Period("up", d(20), d(10)),
        Period("down", d(10), d(10) + timedelta(minutes=50)),
        Period("up", d(10) + timedelta(minutes=50), d(3)),
        Period("down", d(3), d(3) + timedelta(minutes=15)),
        Period("up", d(3) + timedelta(minutes=15), None),
    ]

    day = uptime(periods, [], T0, "24h")
    week = uptime(periods, [], T0, "7d")
    month = uptime(periods, [], T0, "30d")

    assert (day.outages, day.minutes_down, day.percent) == (0, 0, 100.0)
    assert (week.outages, week.minutes_down) == (1, 15)
    assert (month.outages, month.minutes_down) == (2, 65)
    assert week.percent == round(100 * (7 * 24 * 60 - 15) / (7 * 24 * 60), 2)


def test_an_outage_still_going_counts_down_to_now():
    periods = [Period("up", m(0), m(30)), Period("down", m(30), None)]

    result = uptime(periods, [], m(44), "24h")

    assert (result.minutes_down, result.outages) == (14, 1)


def test_online_and_away_time_count_toward_nothing():
    periods = [Period("online", m(0), m(30)), Period("away", m(30), None)]

    result = uptime(periods, [], m(60), "24h")

    assert result.percent is None
    assert (result.minutes_down, result.outages, result.minutes_no_data) == (0, 0, 0)


def test_the_timeline_shows_up_down_and_no_data_in_order():
    periods = [Period("up", m(0), m(60)), Period("down", m(60), m(90)), Period("up", m(90), None)]
    no_data = merge([(m(80), m(100))])

    assert timeline(periods, no_data, m(120)) == [
        Segment("up", m(0), m(60)),
        Segment("down", m(60), m(80)),
        Segment("no_data", m(80), m(100)),
        Segment("up", m(100), m(120)),
    ]


def test_the_timeline_starts_seven_days_back():
    periods = [Period("up", d(30), None)]

    assert timeline(periods, [], T0) == [Segment("up", d(7), T0)]


def test_outages_are_listed_newest_first_with_their_length():
    periods = [
        Period("down", d(40), d(40) + timedelta(minutes=5)),  # older than 30 days
        Period("down", d(20), d(20) + timedelta(minutes=47)),
        Period("up", d(20) + timedelta(minutes=47), m(-14)),
        Period("down", m(-14), None),
    ]

    listed = outages(periods, T0)

    assert [(o.started_at, o.ended_at, o.minutes) for o in listed] == [
        (m(-14), None, 14),
        (d(20), d(20) + timedelta(minutes=47), 47),
    ]


# --- Through the checks and the device page --------------------------------------------------


def test_the_device_page_reports_uptime_from_recorded_checks(confirmed):
    configure(confirmed, watch_new_devices=True)
    run_check(confirmed, scan(PRINTER_HERE), m(0))
    for minute in (1, 2, 3, 4):  # Down at 4 minutes, from the first missed check
        run_check(confirmed, scan(), m(minute))
    for minute in (5, 6):  # The router does not answer: No data from 5 minutes
        run_check(confirmed, scan(router=False), m(minute))
    run_check(confirmed, scan(PRINTER_HERE), m(7))

    page = read_device(confirmed, device_for(confirmed, PRINTER).id, m(10))

    assert page.uptime is not None
    day = next(w for w in page.uptime if w.window == "24h")
    assert (day.minutes_down, day.outages, day.minutes_no_data) == (4, 1, 2)
    # Up 1 minute before and 3 after; Down 4 minutes.
    assert day.percent == 50.0
    assert [w.window for w in page.uptime] == ["24h", "7d", "30d"]
    assert [(s.state, s.start, s.end) for s in page.timeline] == [
        ("up", m(0), m(1)),
        ("down", m(1), m(5)),
        ("no_data", m(5), m(7)),
        ("up", m(7), m(10)),
    ]
    assert [(o.started_at, o.ended_at, o.minutes) for o in page.outages] == [(m(1), m(7), 6)]


def test_uptime_is_absent_for_a_device_that_is_not_watched(confirmed):
    run_check(confirmed, scan(TV_HERE), m(0))
    run_check(confirmed, scan(), m(1))

    page = read_device(confirmed, device_for(confirmed, TV).id, m(5))

    assert page.watched is False
    assert page.uptime is None
    assert [s.state for s in page.timeline] == ["online", "away"]


def test_the_device_page_api_omits_uptime_for_unwatched_devices(confirmed, signed_in):
    now = datetime.now(UTC)
    run_check(confirmed, scan(TV_HERE), now - timedelta(minutes=5))

    response = signed_in.get(f"/api/v1/network/devices/{device_for(confirmed, TV).id}")

    assert response.status_code == 200
    body = response.json()
    assert body["uptime"] is None
    assert body["addresses"][0]["maker"] == "LG"


def test_the_device_page_api_gives_three_windows_for_a_watched_device(confirmed, signed_in):
    configure(confirmed, watch_new_devices=True)
    run_check(confirmed, scan(PRINTER_HERE), datetime.now(UTC) - timedelta(minutes=5))

    response = signed_in.get(f"/api/v1/network/devices/{device_for(confirmed, PRINTER).id}")

    assert response.status_code == 200
    windows = response.json()["uptime"]
    assert [w["window"] for w in windows] == ["24h", "7d", "30d"]
    assert all(w["percent"] == 100.0 and w["minutes_down"] == 0 for w in windows)


def test_an_unknown_device_page_is_not_found(signed_in):
    assert signed_in.get(f"/api/v1/network/devices/{uuid4()}").status_code == 404


def test_a_device_id_must_be_a_uuid(signed_in):
    assert signed_in.get("/api/v1/network/devices/printer").status_code == 422


def test_the_device_page_needs_a_session(client):
    assert client.get(f"/api/v1/network/devices/{uuid4()}").status_code == 401
