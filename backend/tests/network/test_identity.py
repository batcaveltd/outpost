"""AC2: a device is its hardware address; the monitor never joins two of them (R4, R29, R38)."""

from ipaddress import IPv4Address

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.network.checks import run_check
from app.network.models import Activity, Address, Device, IpHistory

from .conftest import at, device_for, host, periods, scan

PHONE = "3c:22:fb:24:24:24"
TABLET = "5c:11:aa:00:00:02"


def test_a_new_ip_keeps_the_device_its_name_settings_and_history(confirmed):
    db = confirmed
    run_check(db, scan(host(PHONE, "192.168.1.24")), at(0))
    device = device_for(db, PHONE)
    device.name = "Chris's laptop"
    device.watched = True
    device.down_after_minutes = 10

    run_check(db, scan(host(PHONE, "192.168.1.31")), at(60))

    assert db.scalar(select(func.count()).select_from(Device)) == 2  # with the router
    same = device_for(db, PHONE)
    assert same.id == device.id
    assert (same.name, same.watched, same.down_after_minutes) == ("Chris's laptop", True, 10)
    # The same history continues: Online since it joined, Up once it was watched.
    assert periods(db, same) == [("online", at(0), at(60)), ("up", at(60), None)]
    address = db.scalars(select(Address).where(Address.hardware_address == PHONE)).one()
    assert address.ip_address == IPv4Address("192.168.1.31")


def test_an_ip_change_is_recorded_on_the_device_and_in_activity(confirmed):
    db = confirmed
    run_check(db, scan(host(PHONE, "192.168.1.24")), at(0))
    run_check(db, scan(host(PHONE, "192.168.1.31")), at(60))

    address = db.scalars(select(Address).where(Address.hardware_address == PHONE)).one()
    ips = db.scalars(
        select(IpHistory)
        .where(IpHistory.address_id == address.id)
        .order_by(IpHistory.first_seen_at)
    ).all()
    assert [(str(h.ip_address), h.first_seen_at, h.last_seen_at) for h in ips] == [
        ("192.168.1.24", at(0), at(0)),
        ("192.168.1.31", at(60), at(60)),
    ]
    entry = db.scalars(select(Activity).where(Activity.kind == "ip_changed")).one()
    assert entry.device_id == address.device_id
    assert entry.at == at(60)
    assert entry.before == {"ip_address": "192.168.1.24", "hardware_address": PHONE}
    assert entry.after == {"ip_address": "192.168.1.31", "hardware_address": PHONE}
    assert entry.source == "monitor"


def test_answering_from_the_same_ip_records_no_ip_change(confirmed):
    db = confirmed
    run_check(db, scan(host(PHONE, "192.168.1.24")), at(0))
    run_check(db, scan(host(PHONE, "192.168.1.24")), at(60))

    assert db.scalars(select(Activity).where(Activity.kind == "ip_changed")).all() == []
    history = db.scalars(select(IpHistory).join(Address).where(Address.hardware_address == PHONE))
    assert [(h.first_seen_at, h.last_seen_at) for h in history] == [(at(0), at(60))]


def test_a_second_hardware_address_on_a_known_ip_is_a_second_device(confirmed):
    db = confirmed
    run_check(db, scan(host(PHONE, "192.168.1.24")), at(0))
    run_check(db, scan(host(TABLET, "192.168.1.24")), at(60))

    assert device_for(db, PHONE).id != device_for(db, TABLET).id
    assert device_for(db, TABLET).review_state == "new"


def test_two_hardware_addresses_in_one_scan_are_two_devices(confirmed):
    db = confirmed
    run_check(db, scan(host(PHONE, "192.168.1.24"), host(TABLET, "192.168.1.25")), at(0))

    assert device_for(db, PHONE).id != device_for(db, TABLET).id


def test_the_database_refuses_one_hardware_address_on_two_devices(confirmed):
    db = confirmed
    run_check(db, scan(host(PHONE, "192.168.1.24"), host(TABLET, "192.168.1.25")), at(0))
    tablet = device_for(db, TABLET)

    with pytest.raises(IntegrityError), db.begin_nested():
        db.add(
            Address(
                device_id=tablet.id,
                hardware_address=PHONE,
                is_private=False,
                ip_address=IPv4Address("192.168.1.25"),
                first_seen_at=at(0),
                last_seen_at=at(0),
            )
        )
        db.flush()
