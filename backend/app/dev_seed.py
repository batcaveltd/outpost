"""Development fixtures, loaded on `api` start when `DEV_SEED=true` (set in compose.yaml only).

Idempotent: running it again changes nothing. `outpost-dev` is a dev fixture, not a secret.
It sets the dev password, confirms the mock range, and adds the mock devices that are kept
or marked Not recognized. The two New devices in `dev/fake_network.json` are left for the
monitor's fake scanner to find, as it would on a real network.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from ipaddress import IPv4Address
from pathlib import Path

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import get_account, hash_password
from app.config import get_settings
from app.db import engine
from app.network.checks import monitor_state
from app.network.models import Address, Device, IpHistory, StatePeriod
from app.network.scanner import Host, normalize_mac
from app.network.settings import NetworkSettingsUpdate, read_settings, update_settings

DEV_PASSWORD = "outpost-dev"
DEV_RANGE = "192.168.1.0/24"


@dataclass(frozen=True)
class MockDevice:
    hardware_address: str
    name: str | None
    watched: bool
    review_state: str
    state: str
    # Minutes since it last answered; 0 means it answers now.
    silent_minutes: int = 0
    down_after_minutes: int | None = None
    first_seen_days: int = 30


# Chris's side of each mock device, by hardware address; the rest is in the fake network file.
MOCK_DEVICES = (
    MockDevice("74:83:c2:10:00:01", "Router", True, "kept", "up"),
    MockDevice("00:11:32:aa:20:10", "Basement NAS", True, "kept", "up"),
    MockDevice("ec:71:db:3c:61:61", "Front door camera", True, "kept", "up"),
    MockDevice("44:61:32:35:00:35", "Thermostat", True, "kept", "up", down_after_minutes=10),
    MockDevice("00:80:77:42:42:42", "Office printer", True, "kept", "down", silent_minutes=15),
    MockDevice("3c:22:fb:24:24:24", "Chris's laptop", False, "kept", "online"),
    MockDevice("a8:23:fe:70:70:70", "Living room TV", False, "kept", "away", silent_minutes=180),
    MockDevice(
        "7c:9e:bd:55:01:3a",
        None,
        False,
        "not_recognized",
        "away",
        silent_minutes=90,
        first_seen_days=4,
    ),
)


def fake_network_hosts() -> dict[str, Host]:
    """The devices in the fake network file, by hardware address, whether answering or not."""
    data = json.loads(Path(get_settings().fake_network_file).read_text())
    return {
        normalize_mac(d["hardware_address"]): Host(
            normalize_mac(d["hardware_address"]),
            IPv4Address(d["ip_address"]),
            d.get("maker"),
            d.get("reported_name"),
        )
        for d in data["devices"]
    }


def _seed_device(session: Session, mock: MockDevice, host: Host, now: datetime) -> None:
    first_seen = now - timedelta(days=mock.first_seen_days)
    last_seen = now - timedelta(minutes=mock.silent_minutes)
    missed = last_seen + timedelta(minutes=1) if mock.silent_minutes else None
    device = Device(
        name=mock.name,
        review_state=mock.review_state,
        watched=mock.watched,
        down_after_minutes=mock.down_after_minutes,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
        first_missed_at=missed,
        state=mock.state,
    )
    session.add(device)
    session.flush()
    address = Address(
        device_id=device.id,
        hardware_address=host.hardware_address,
        is_private=host.is_private,
        maker=host.maker,
        reported_name=host.reported_name,
        ip_address=host.ip_address,
        first_seen_at=first_seen,
        last_seen_at=last_seen,
    )
    session.add(address)
    session.flush()
    session.add(
        IpHistory(
            address_id=address.id,
            ip_address=address.ip_address,
            first_seen_at=first_seen,
            last_seen_at=last_seen,
        )
    )
    if missed is None:
        session.add(StatePeriod(device_id=device.id, state=mock.state, started_at=first_seen))
    else:
        answering = "up" if mock.watched else "online"
        session.add(
            StatePeriod(
                device_id=device.id, state=answering, started_at=first_seen, ended_at=missed
            )
        )
        session.add(StatePeriod(device_id=device.id, state=mock.state, started_at=missed))


def seed(session: Session, now: datetime) -> bool:
    """Write whatever is missing. Returns whether anything was written."""
    wrote = False
    if get_account(session) is None:
        session.add(
            Account(password_hash=hash_password(DEV_PASSWORD), created_at=now, updated_at=now)
        )
        wrote = True
    if read_settings(session).values.network_range is None:
        update_settings(session, NetworkSettingsUpdate(network_range=DEV_RANGE), now)
        state = monitor_state(session)
        state.range_found = DEV_RANGE
        state.range_confirmed_at = now
        wrote = True
    if not session.scalar(select(exists().where(Device.id.is_not(None)))):
        hosts = fake_network_hosts()
        for mock in MOCK_DEVICES:
            _seed_device(session, mock, hosts[mock.hardware_address], now)
        wrote = True
    session.flush()
    return wrote


def main() -> None:
    if not get_settings().dev_seed:
        return
    with Session(engine()) as session, session.begin():
        if seed(session, datetime.now(UTC)):
            print(
                f"dev seed: password {DEV_PASSWORD!r}, range {DEV_RANGE}, mock devices", flush=True
            )


if __name__ == "__main__":
    main()
