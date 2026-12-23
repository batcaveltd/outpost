"""AC4: a silent router and a heartbeat gap each give one No data period and no state change."""

from datetime import timedelta
from ipaddress import IPv4Address, IPv4Network

from sqlalchemy import select

from app.network.checks import monitor_state, run_check
from app.network.models import Activity, Check, NoDataPeriod
from app.network.monitor import note_heartbeat, startup
from app.network.scanner import HostNetwork

from .conftest import at, configure, device_for, host, periods, scan

PRINTER = "00:80:77:42:42:42"
TV = "a8:23:fe:70:70:70"
HOME = HostNetwork("eth0", IPv4Network("192.168.1.0/24"), IPv4Address("192.168.1.1"))


def printer_and_tv(db) -> None:
    """A watched printer and an unwatched TV, both answering at 0 s."""
    run_check(db, scan(host(PRINTER, "192.168.1.42"), host(TV, "192.168.1.70")), at(0))
    device_for(db, PRINTER).watched = True
    device_for(db, PRINTER).state = "up"


def no_data(db) -> list[tuple[str, object, object]]:
    rows = db.scalars(select(NoDataPeriod).order_by(NoDataPeriod.started_at))
    return [(p.reason, p.started_at, p.ended_at) for p in rows]


def states(db) -> tuple[str, str]:
    return device_for(db, PRINTER).state, device_for(db, TV).state


def test_a_silent_router_opens_one_no_data_period_and_changes_no_state(confirmed):
    printer_and_tv(confirmed)
    tv_periods = periods(confirmed, device_for(confirmed, TV))

    for second in range(60, 601, 60):
        run_check(confirmed, scan(router=False), at(second))

    assert states(confirmed) == ("up", "online")
    assert periods(confirmed, device_for(confirmed, TV)) == tv_periods
    assert no_data(confirmed) == [("gateway_silent", at(60), None)]
    outcomes = confirmed.scalars(select(Check.outcome).order_by(Check.started_at)).all()
    assert outcomes == ["ok"] + ["gateway_silent"] * 10


def test_the_no_data_period_ends_when_the_router_answers_again(confirmed):
    printer_and_tv(confirmed)
    for second in (60, 120, 180):
        run_check(confirmed, scan(router=False), at(second))

    run_check(confirmed, scan(host(PRINTER, "192.168.1.42"), host(TV, "192.168.1.70")), at(240))

    assert no_data(confirmed) == [("gateway_silent", at(60), at(240))]
    entries = confirmed.scalars(select(Activity).where(Activity.kind == "no_data")).all()
    assert [(e.at, e.detail) for e in entries] == [
        (at(240), "No data for 3 minutes: the monitor could not reach the router.")
    ]


def test_checks_missed_before_no_data_do_not_count_towards_down(confirmed):
    printer_and_tv(confirmed)
    run_check(confirmed, scan(host(TV, "192.168.1.70")), at(60))  # the printer misses one
    for second in range(120, 601, 60):
        run_check(confirmed, scan(router=False), at(second))

    run_check(confirmed, scan(host(TV, "192.168.1.70")), at(660))  # first miss after the gap

    assert device_for(confirmed, PRINTER).state == "up"
    run_check(confirmed, scan(host(TV, "192.168.1.70")), at(720))
    printer = device_for(confirmed, PRINTER)
    assert printer.state == "down"
    assert periods(confirmed, printer)[-1] == ("down", at(660), None)


def test_a_heartbeat_gap_is_one_no_data_period_and_changes_no_state(confirmed):
    printer_and_tv(confirmed)

    note_heartbeat(confirmed, at(3600))
    note_heartbeat(confirmed, at(3605))

    assert no_data(confirmed) == [("monitor_off", at(0), at(3600))]
    assert states(confirmed) == ("up", "online")
    entry = confirmed.scalars(select(Activity).where(Activity.kind == "no_data")).one()
    assert entry.detail == "No data for 60 minutes: the monitor was off."


def test_a_heartbeat_gap_found_at_startup_is_recorded(confirmed):
    printer_and_tv(confirmed)

    startup(confirmed, at(900), HOME)

    assert no_data(confirmed) == [("monitor_off", at(0), at(900))]
    assert monitor_state(confirmed).heartbeat_at == at(900)


def test_a_gap_of_up_to_two_check_intervals_is_not_no_data(confirmed):
    configure(confirmed, check_interval_seconds=60)
    printer_and_tv(confirmed)

    note_heartbeat(confirmed, at(120))

    assert no_data(confirmed) == []


def test_a_router_silence_open_when_the_monitor_stopped_ends_at_the_last_heartbeat(confirmed):
    printer_and_tv(confirmed)
    run_check(confirmed, scan(router=False), at(60))

    note_heartbeat(confirmed, at(60) + timedelta(hours=2))

    assert no_data(confirmed) == [
        ("gateway_silent", at(60), at(60)),
        ("monitor_off", at(60), at(60) + timedelta(hours=2)),
    ]
