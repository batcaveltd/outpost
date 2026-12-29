"""Reading what the DNS check recorded (PRD-0003): its row, its failures, and the device at
the server's address. `dns_check.py` writes these records; the Discord outbox and the daily
summary only read them, so this module imports neither."""

from dataclasses import dataclass
from datetime import datetime
from ipaddress import IPv4Address, ip_address
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.network.models import Activity, Address, Device, DnsPeriod, DnsState

STATE_TITLES = {
    "internet_failing": "DNS cannot look up internet names",
    "not_answering": "DNS is not answering",
}


def dns_state(session: Session) -> DnsState:
    """The one DNS row, created on first use."""
    row = session.scalar(select(DnsState))
    if row is None:
        row = DnsState(failed_checks=0, failing_kind_checks=0)
        session.add(row)
        session.flush()
    return row


def open_failure(session: Session) -> DnsPeriod | None:
    return session.scalar(select(DnsPeriod).where(DnsPeriod.ended_at.is_(None)))


@dataclass(frozen=True)
class ServerDevice:
    id: UUID
    name: str
    # Whether it answered the last device check.
    answers: bool


def server_device(session: Session, server: str) -> ServerDevice | None:
    """The device Outpost knows at the DNS server's address (R21)."""
    if ip_address(server).version != 4:
        return None
    device = session.scalar(
        select(Device)
        .join(Address, Address.device_id == Device.id)
        .where(Address.ip_address == IPv4Address(server))
        .order_by(Address.last_seen_at.desc())
        .limit(1)
    )
    if device is None:
        return None
    answers = device.first_missed_at is None and device.state in ("up", "online")
    return ServerDevice(device.id, device.name or "Unnamed device", answers)


def failure_of(session: Session, entry: Activity) -> DnsPeriod | None:
    """The failure an Activity entry started."""
    since = (entry.after or {}).get("since")
    if not isinstance(since, str):
        return None
    return session.scalar(
        select(DnsPeriod).where(DnsPeriod.started_at == datetime.fromisoformat(since)).limit(1)
    )


def failures_in(session: Session, start: datetime, end: datetime) -> list[DnsPeriod]:
    """Failures that overlap `start` to `end`, oldest first."""
    return list(
        session.scalars(
            select(DnsPeriod)
            .where(
                DnsPeriod.started_at < end,
                or_(DnsPeriod.ended_at.is_(None), DnsPeriod.ended_at > start),
            )
            .order_by(DnsPeriod.started_at)
        )
    )
