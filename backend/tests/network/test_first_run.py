"""AC1: nothing is scanned until the range is confirmed; the first scan records every device."""

from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address, IPv4Network

from sqlalchemy import func, select

from app.network.checks import monitor_state
from app.network.models import Activity, Address, Check, Device
from app.network.monitor import startup, tick
from app.network.routes import read_monitor_status
from app.network.scanner import HostNetwork

from .conftest import T0, RecordingScanner, at, configure, host, scan

MONITOR = "/api/v1/network/monitor"
CONFIRM = "/api/v1/network/range/confirm"
HOME = HostNetwork("eth0", IPv4Network("192.168.1.0/24"), IPv4Address("192.168.1.1"))
FIRST_SCAN = scan(
    host("00:11:32:aa:20:10", "192.168.1.10", "Synology", "DS920"),
    host("a4:cf:12:4f:2a:90", "192.168.1.83", "Espressif", "esp-4f2a"),
    host("da:31:7b:02:c4:6e", "192.168.1.97"),
)


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_nothing_is_scanned_until_the_range_is_confirmed(db):
    startup(db, T0, HOME)
    scanner = RecordingScanner(FIRST_SCAN)

    for minute in range(5):
        assert tick(db, scanner, lambda m=minute: at(60 * m)) == "waiting"

    assert scanner.calls == []
    assert count(db, Device) == 0
    assert count(db, Check) == 0


def test_the_monitor_offers_the_range_found_from_its_own_address(signed_in, db):
    startup(db, datetime.now(UTC), HOME)

    body = signed_in.get(MONITOR).json()

    assert body["status"] == "waiting_for_range"
    assert body["range_found"] == "192.168.1.0/24"
    assert body["network_range"] is None
    assert body["last_check_finished_at"] is None


def test_the_first_scan_after_confirming_records_every_device_unwatched(signed_in, db):
    startup(db, T0, HOME)
    scanner = RecordingScanner(FIRST_SCAN)

    response = signed_in.post(CONFIRM, json={"network_range": "192.168.1.0/24"})
    assert response.status_code == 200
    assert response.json()["network_range"] == "192.168.1.0/24"
    assert tick(db, scanner, lambda: at(5)) == "checked"

    assert scanner.calls == [IPv4Network("192.168.1.0/24")]
    devices = db.scalars(select(Device)).all()
    assert len(devices) == 4  # the router and three others
    assert {(d.review_state, d.watched, d.state) for d in devices} == {("new", False, "online")}
    assert count(db, Address) == 4
    kinds = db.scalars(select(Activity.kind)).all()
    assert kinds == ["device_new"] * 4
    check = db.scalars(select(Check)).one()
    assert (check.outcome, check.devices_answering) == ("ok", 4)


def test_the_first_scan_watches_new_devices_when_the_setting_is_on(db):
    configure(db, network_range="192.168.1.0/24", watch_new_devices=True)

    tick(db, RecordingScanner(FIRST_SCAN), lambda: T0)

    devices = db.scalars(select(Device)).all()
    assert {(d.review_state, d.watched, d.state) for d in devices} == {("new", True, "up")}


def test_the_first_scan_records_what_each_device_reports(db):
    configure(db, network_range="192.168.1.0/24")

    tick(db, RecordingScanner(FIRST_SCAN), lambda: T0)

    rows = {
        a.hardware_address: (str(a.ip_address), a.maker, a.reported_name, a.is_private)
        for a in db.scalars(select(Address))
    }
    assert rows["a4:cf:12:4f:2a:90"] == ("192.168.1.83", "Espressif", "esp-4f2a", False)
    assert rows["da:31:7b:02:c4:6e"] == ("192.168.1.97", None, None, True)


def test_a_check_runs_once_per_check_interval(db):
    configure(db, network_range="192.168.1.0/24", check_interval_seconds=60)
    scanner = RecordingScanner(FIRST_SCAN)

    assert tick(db, scanner, lambda: at(0)) == "checked"
    assert tick(db, scanner, lambda: at(59)) == "idle"
    assert tick(db, scanner, lambda: at(60)) == "checked"

    assert len(scanner.calls) == 2


def test_the_header_says_checking_and_how_long_ago_the_last_check_finished(db):
    configure(db, network_range="192.168.1.0/24")
    tick(db, RecordingScanner(FIRST_SCAN), lambda: T0)

    status = read_monitor_status(db, T0 + timedelta(seconds=12))

    assert status.status == "checking"
    assert status.seconds_since_last_check == 12
    assert status.check_interval_seconds == 60


def test_the_header_says_not_checking_once_the_heartbeat_is_stale(db):
    configure(db, network_range="192.168.1.0/24")
    tick(db, RecordingScanner(FIRST_SCAN), lambda: T0)

    status = read_monitor_status(db, T0 + timedelta(minutes=5))

    assert status.status == "not_checking"
    assert status.seconds_since_last_check == 300


def test_the_monitor_status_reads_checking_over_http(signed_in, db):
    configure(db, network_range="192.168.1.0/24")
    monitor_state(db).heartbeat_at = datetime.now(UTC)

    body = signed_in.get(MONITOR).json()

    assert body["status"] == "checking"
    assert body["network_range"] == "192.168.1.0/24"


def test_an_invalid_range_is_rejected_and_nothing_is_confirmed(signed_in):
    for bad in ["192.168.1.5/24", "10.0.0.0/8", "not a range"]:
        assert signed_in.post(CONFIRM, json={"network_range": bad}).status_code == 422
    assert signed_in.get(MONITOR).json()["status"] == "waiting_for_range"


def test_the_range_can_be_confirmed_only_once(signed_in):
    assert signed_in.post(CONFIRM, json={"network_range": "192.168.1.0/24"}).status_code == 200

    response = signed_in.post(CONFIRM, json={"network_range": "192.168.2.0/24"})

    assert response.status_code == 409
    assert signed_in.get(MONITOR).json()["network_range"] == "192.168.1.0/24"


def test_monitor_routes_need_a_session(client):
    assert client.get(MONITOR).status_code == 401
    response = client.post(CONFIRM, json={"network_range": "192.168.1.0/24"})
    assert response.status_code == 401
