"""AC3: Down only past the down-after time, outage from the first missed check; Away at once."""

from sqlalchemy import select

from app.network.checks import run_check
from app.network.models import Activity

from .conftest import at, configure, device_for, host, periods, scan

PRINTER = "00:80:77:42:42:42"
TV = "a8:23:fe:70:70:70"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host(TV, "192.168.1.70", "LG")


def watched_printer(db) -> None:
    """The printer joins at 0 s and is watched from the start."""
    configure(db, watch_new_devices=True)
    run_check(db, scan(PRINTER_HERE), at(0))


def test_a_watched_device_stays_up_until_its_down_after_time_has_passed(confirmed):
    watched_printer(confirmed)

    for second in (60, 120, 180):  # 180 s is not more than the 3-minute default
        run_check(confirmed, scan(), at(second))
        assert device_for(confirmed, PRINTER).state == "up"


def test_a_watched_device_turns_down_at_the_first_check_past_its_down_after_time(confirmed):
    watched_printer(confirmed)
    for second in (60, 120, 180):
        run_check(confirmed, scan(), at(second))

    run_check(confirmed, scan(), at(240))

    printer = device_for(confirmed, PRINTER)
    assert printer.state == "down"
    assert periods(confirmed, printer) == [
        ("up", at(0), at(60)),
        ("down", at(60), None),  # the outage starts at the first missed check
    ]
    change = confirmed.scalars(
        select(Activity).where(
            Activity.kind == "state_changed", Activity.after["state"].astext == "down"
        )
    ).one()
    assert change.at == at(240)
    assert change.before == {"state": "up"}


def test_one_missed_check_never_makes_a_device_down(confirmed):
    configure(confirmed, check_interval_seconds=120, down_after_minutes=1)
    watched_printer(confirmed)

    run_check(confirmed, scan(), at(120))  # 2 minutes > 1 minute, but only one miss
    assert device_for(confirmed, PRINTER).state == "up"

    run_check(confirmed, scan(), at(240))
    printer = device_for(confirmed, PRINTER)
    assert printer.state == "down"
    assert periods(confirmed, printer)[-1] == ("down", at(120), None)


def test_a_device_down_after_time_overrides_the_setting(confirmed):
    watched_printer(confirmed)
    device_for(confirmed, PRINTER).down_after_minutes = 10

    for second in range(60, 601, 60):  # 600 s is not more than 10 minutes
        run_check(confirmed, scan(), at(second))
    assert device_for(confirmed, PRINTER).state == "up"

    run_check(confirmed, scan(), at(660))
    assert device_for(confirmed, PRINTER).state == "down"


def test_a_down_device_that_answers_again_is_up_and_the_outage_ends(confirmed):
    watched_printer(confirmed)
    for second in (60, 120, 180, 240):
        run_check(confirmed, scan(), at(second))

    run_check(confirmed, scan(PRINTER_HERE), at(300))

    printer = device_for(confirmed, PRINTER)
    assert printer.state == "up"
    assert periods(confirmed, printer)[-2:] == [("down", at(60), at(300)), ("up", at(300), None)]


def test_answering_again_before_the_down_after_time_records_no_outage(confirmed):
    watched_printer(confirmed)
    run_check(confirmed, scan(), at(60))
    run_check(confirmed, scan(), at(120))

    run_check(confirmed, scan(PRINTER_HERE), at(180))

    printer = device_for(confirmed, PRINTER)
    assert printer.state == "up"
    assert periods(confirmed, printer) == [("up", at(0), None)]


def test_a_device_that_is_not_watched_turns_away_at_its_first_missed_check(confirmed):
    run_check(confirmed, scan(TV_HERE), at(0))

    run_check(confirmed, scan(), at(60))

    tv = device_for(confirmed, TV)
    assert tv.state == "away"
    assert periods(confirmed, tv) == [("online", at(0), at(60)), ("away", at(60), None)]


def test_a_device_that_is_not_watched_is_online_again_when_it_answers(confirmed):
    run_check(confirmed, scan(TV_HERE), at(0))
    run_check(confirmed, scan(), at(60))

    run_check(confirmed, scan(TV_HERE), at(120))

    tv = device_for(confirmed, TV)
    assert tv.state == "online"
    assert periods(confirmed, tv)[-1] == ("online", at(120), None)


def test_a_device_that_is_not_watched_is_never_down(confirmed):
    run_check(confirmed, scan(TV_HERE), at(0))

    for second in range(60, 1200, 60):
        run_check(confirmed, scan(), at(second))

    assert device_for(confirmed, TV).state == "away"
    assert [p[0] for p in periods(confirmed, device_for(confirmed, TV))] == ["online", "away"]
