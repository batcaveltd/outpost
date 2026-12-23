"""Helpers for monitor tests: scripted scans and explicit times, never the real clock."""

from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address, IPv4Network

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.network.models import Address, Device, StatePeriod
from app.network.scanner import Host, ScanResult
from app.network.settings import NetworkSettingsUpdate, update_settings

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)
GATEWAY = Host("74:83:c2:10:00:01", IPv4Address("192.168.1.1"), "Ubiquiti", "UDM-Pro")


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def host(mac: str, ip: str, maker: str | None = None, name: str | None = None) -> Host:
    return Host(mac, IPv4Address(ip), maker, name)


def scan(*hosts: Host, router: bool = True) -> ScanResult:
    """A scan in which the router answered (unless `router=False`) along with `hosts`."""
    if not router:
        return ScanResult(gateway_answered=False)
    return ScanResult(gateway_answered=True, hosts=[GATEWAY, *hosts])


def configure(db: Session, **values: object) -> None:
    update_settings(db, NetworkSettingsUpdate.model_validate(values), T0 - timedelta(days=1))


def device_for(db: Session, mac: str) -> Device:
    address = db.scalars(select(Address).where(Address.hardware_address == mac)).one()
    return db.get_one(Device, address.device_id)


def periods(db: Session, device: Device) -> list[tuple[str, datetime, datetime | None]]:
    rows = db.scalars(
        select(StatePeriod)
        .where(StatePeriod.device_id == device.id)
        .order_by(StatePeriod.started_at, StatePeriod.ended_at.asc().nulls_last())
    )
    return [(p.state, p.started_at, p.ended_at) for p in rows]


class RecordingScanner:
    """Returns the scripted result and remembers each range it was asked to scan."""

    def __init__(self, result: ScanResult) -> None:
        self.result = result
        self.calls: list[IPv4Network] = []

    def scan(self, network: IPv4Network) -> ScanResult:
        self.calls.append(network)
        return self.result


@pytest.fixture
def confirmed(db: Session) -> Session:
    """A database whose range is confirmed as 192.168.1.0/24, with default settings."""
    configure(db, network_range="192.168.1.0/24")
    return db
