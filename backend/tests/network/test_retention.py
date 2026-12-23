"""AC4: retention deletes history older than the setting and keeps open periods, devices,
addresses and settings (R61)."""

from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address

from sqlalchemy import func, select

from app.chat.models import ChatMessage
from app.network.checks import monitor_state
from app.network.models import (
    Activity,
    Address,
    Alert,
    Check,
    Device,
    IpHistory,
    NoDataPeriod,
    StatePeriod,
)
from app.network.monitor import tick
from app.network.retention import delete_old_history, months_before, run_retention_if_due
from app.network.settings import read_settings

from .conftest import RecordingScanner, configure, scan

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
# 12 months by default: the cutoff is Dec 20, 2025.
OLD = NOW - timedelta(days=400)
RECENT = NOW - timedelta(days=30)


def count(db, model) -> int:
    db.flush()
    return db.scalar(select(func.count()).select_from(model)) or 0


def a_device(db) -> Device:
    device = Device(
        review_state="kept", watched=True, first_seen_at=OLD, last_seen_at=NOW, state="up"
    )
    db.add(device)
    db.flush()
    address = Address(
        device_id=device.id,
        hardware_address="00:80:77:42:42:42",
        is_private=False,
        ip_address=IPv4Address("192.168.1.42"),
        first_seen_at=OLD,
        last_seen_at=NOW,
    )
    db.add(address)
    db.flush()
    db.add(
        IpHistory(
            address_id=address.id,
            ip_address=address.ip_address,
            first_seen_at=OLD,
            last_seen_at=OLD,
        )
    )
    db.flush()
    return device


def a_check(db, at: datetime) -> Check:
    check = Check(
        network_range="192.168.1.0/24",
        started_at=at,
        finished_at=at,
        devices_answering=1,
        outcome="ok",
    )
    db.add(check)
    return check


def an_entry_with_alert(db, device: Device, at: datetime) -> Activity:
    entry = Activity(
        at=at, kind="state_changed", device_id=device.id, detail="Down.", source="monitor"
    )
    db.add(entry)
    db.flush()
    alert = Alert(activity_id=entry.id, kind="down", text="Down.", changed_at=at, sent_at=at)
    db.add(alert)
    db.flush()
    db.add(ChatMessage(at=at, author="outpost", kind="alert", text="Down.", alert_id=alert.id))
    db.flush()
    return entry


def test_history_older_than_the_setting_is_deleted_and_newer_history_kept(db):
    device = a_device(db)
    a_check(db, OLD)
    kept_check = a_check(db, RECENT)
    an_entry_with_alert(db, device, OLD)
    recent = an_entry_with_alert(db, device, RECENT)
    db.add(Alert(kind="test", text="Test alert.", changed_at=OLD, sent_at=OLD))
    db.add(ChatMessage(at=OLD, author="chris", kind="question", text="What is down?"))
    db.flush()

    result = delete_old_history(db, NOW)

    assert result.cutoff == datetime(2025, 12, 20, 12, 0, tzinfo=UTC)
    assert db.scalars(select(Check.id)).all() == [kept_check.id]
    assert db.scalars(select(Activity.id)).all() == [recent.id]
    assert [a.activity_id for a in db.scalars(select(Alert))] == [recent.id]
    assert [m.at for m in db.scalars(select(ChatMessage))] == [RECENT]
    assert (result.checks, result.activity, result.chat_messages) == (1, 1, 2)


def test_a_closed_period_is_deleted_by_its_end_and_an_open_one_is_kept(db):
    device = a_device(db)
    db.add_all(
        [
            # Ended before the cutoff: deleted.
            StatePeriod(device_id=device.id, state="up", started_at=OLD, ended_at=OLD),
            # Began before the cutoff, ended after it: kept.
            StatePeriod(device_id=device.id, state="down", started_at=OLD, ended_at=RECENT),
            # Began before the cutoff and still open: kept until it ends.
            StatePeriod(device_id=device.id, state="up", started_at=RECENT - timedelta(days=500)),
        ]
    )
    db.flush()

    result = delete_old_history(db, NOW)

    assert result.state_periods == 1
    assert sorted((p.state, p.ended_at is None) for p in db.scalars(select(StatePeriod))) == [
        ("down", False),
        ("up", True),
    ]


def test_an_open_no_data_period_keeps_its_activity_entry(db):
    closed = NoDataPeriod(reason="monitor_off", started_at=OLD, ended_at=OLD + timedelta(hours=1))
    still_open = NoDataPeriod(reason="gateway_silent", started_at=OLD)
    db.add_all([closed, still_open])
    db.flush()
    for period in (closed, still_open):
        db.add(
            Activity(
                at=period.started_at,
                kind="no_data",
                no_data_period_id=period.id,
                detail="No data.",
                source="monitor",
            )
        )
    db.flush()

    result = delete_old_history(db, NOW)

    assert result.no_data_periods == 1
    assert db.scalars(select(NoDataPeriod.id)).all() == [still_open.id]
    assert db.scalars(select(Activity.no_data_period_id)).all() == [still_open.id]


def test_devices_addresses_and_settings_are_never_deleted(db):
    configure(db, retention_months=1, down_after_minutes=7)
    device = a_device(db)
    device.first_seen_at = device.last_seen_at = OLD
    db.flush()

    delete_old_history(db, NOW)

    assert count(db, Device) == 1
    assert count(db, Address) == 1
    assert count(db, IpHistory) == 1
    values = read_settings(db).values
    assert (values.retention_months, values.down_after_minutes) == (1, 7)


def test_the_retention_setting_sets_the_cutoff(db):
    configure(db, retention_months=1)
    a_check(db, NOW - timedelta(days=40))
    a_check(db, NOW - timedelta(days=20))
    db.flush()

    result = delete_old_history(db, NOW)

    assert result.cutoff == datetime(2026, 11, 20, 12, 0, tzinfo=UTC)
    assert result.checks == 1
    assert count(db, Check) == 1


def test_a_month_back_from_the_31st_is_the_last_day_of_a_shorter_month():
    at = datetime(2026, 3, 31, 9, 30, tzinfo=UTC)

    assert months_before(at, 1) == datetime(2026, 2, 28, 9, 30, tzinfo=UTC)
    assert months_before(at, 15) == datetime(2024, 12, 31, 9, 30, tzinfo=UTC)


def test_retention_runs_at_most_once_a_day(db):
    assert run_retention_if_due(db, NOW) is not None
    a_check(db, OLD)
    db.flush()

    assert run_retention_if_due(db, NOW + timedelta(hours=23)) is None
    assert count(db, Check) == 1

    assert run_retention_if_due(db, NOW + timedelta(days=1)) is not None
    assert count(db, Check) == 0


def test_the_monitor_loop_runs_retention(db):
    a_check(db, OLD)
    db.flush()

    tick(db, RecordingScanner(scan()), lambda: NOW)

    assert monitor_state(db).retention_ran_at == NOW
    assert count(db, Check) == 0
