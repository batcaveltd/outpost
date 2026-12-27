"""One check: turn a scan into devices, addresses, state periods, No data and activity.

`run_check` is a plain function of the session, the scan and the clock, so tests drive it
with scripted scans and explicit times.

State rules (PRD R10, R13, Q10):

- A device that answers is Up if watched, Online if not.
- A watched device that stops answering stays Up until a check finds more than its
  down-after time has passed since it last answered. It then turns Down, and the outage
  starts at the first check it missed. One missed check never makes it Down, so it turns
  Down at the second missed check at the earliest.
- A device that is not watched turns Away at its first missed check.
- A check where the router does not answer is No data: nothing about devices is recorded,
  and a No data period stays open until the router answers again (R19). Missed checks
  before a No data period are forgotten when it ends, so no outage spans one.

Alerts (rules in `alerts.py`): Down, Up, a new hardware address, and a Not recognized
device back after more than its down-after time (R31). The first check after a heartbeat gap
also writes the restart summary to chat (R21), and the first scan writes how many devices it
found (R2).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from ipaddress import IPv4Address, IPv4Network
from uuid import UUID

from sqlalchemy import exists, func, select, update
from sqlalchemy.orm import Session

from app.discord.outbox import queue_no_data
from app.network.alerts import (
    AlertRules,
    alert_down,
    alert_new_device,
    alert_rejoin,
    alert_up,
    clock,
    default_notifier,
    first_scan_message,
    length,
    restart_summary,
    send_quiet_hours_summary,
)
from app.network.models import (
    Activity,
    Address,
    Check,
    Device,
    IpHistory,
    MonitorState,
    NoDataPeriod,
    StatePeriod,
)
from app.network.notifier import Notifier
from app.network.scanner import Host, ScanResult
from app.network.settings import NetworkSettings, read_settings

NO_DATA_CAUSES = {
    "monitor_off": "the monitor was off",
    "gateway_silent": "the monitor could not reach the router",
}


class RangeNotConfirmed(Exception):
    """A check was asked for before Chris confirmed the network range (R1)."""


def monitor_state(session: Session) -> MonitorState:
    """The one monitor row, created on first use."""
    state = session.scalar(select(MonitorState))
    if state is None:
        state = MonitorState()
        session.add(state)
        session.flush()
    return state


def display_name(device: Device) -> str:
    return device.name or "Unnamed device"


def _minutes(span: timedelta) -> str:
    minutes = max(1, round(span.total_seconds() / 60))
    return f"{minutes} minute{'s' if minutes != 1 else ''}"


# --- No data ---------------------------------------------------------------------------------


def open_no_data(session: Session, reason: str, at: datetime) -> NoDataPeriod:
    """Open a No data period for `reason`, or return the one already open."""
    period = session.scalar(
        select(NoDataPeriod).where(NoDataPeriod.reason == reason, NoDataPeriod.ended_at.is_(None))
    )
    if period is None:
        period = NoDataPeriod(reason=reason, started_at=at)
        session.add(period)
        session.flush()
    return period


def close_no_data(session: Session, reason: str, at: datetime) -> NoDataPeriod | None:
    """End the open period for `reason`, if any, and record it in Activity."""
    period = session.scalar(
        select(NoDataPeriod).where(NoDataPeriod.reason == reason, NoDataPeriod.ended_at.is_(None))
    )
    if period is None:
        return None
    period.ended_at = max(at, period.started_at)
    _record_no_data(session, period)
    return period


def record_closed_no_data(
    session: Session, reason: str, started_at: datetime, ended_at: datetime
) -> NoDataPeriod:
    """A No data period whose both ends are already known, such as a heartbeat gap."""
    period = NoDataPeriod(reason=reason, started_at=started_at, ended_at=ended_at)
    session.add(period)
    session.flush()
    _record_no_data(session, period)
    return period


def _record_no_data(session: Session, period: NoDataPeriod) -> None:
    if period.ended_at is None:
        return
    session.add(
        Activity(
            at=period.ended_at,
            kind="no_data",
            no_data_period_id=period.id,
            detail=f"No data for {_minutes(period.ended_at - period.started_at)}: "
            f"{NO_DATA_CAUSES[period.reason]}.",
            source="monitor",
        )
    )
    # Checks missed before the gap say nothing about what happened during it.
    session.execute(
        update(Device)
        .where(Device.state.in_(("up", "online")), Device.first_missed_at.is_not(None))
        .values(first_missed_at=None)
    )
    session.flush()
    # Posted to the Discord channel without a mention (R15); it ended just now.
    queue_no_data(session, read_settings(session).values, period, period.ended_at)


# --- States ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class StateChange:
    entry: Activity
    # When the new state started, and when the state it replaced had started.
    starts_at: datetime
    previous_since: datetime | None


def _state_detail(
    device: Device,
    new_state: str,
    starts_at: datetime,
    previous_since: datetime | None,
    noticed_at: datetime,
    settings: NetworkSettings,
) -> str:
    if new_state == "down":
        minutes = round(down_after(device, settings).total_seconds() / 60)
        return (
            f"Stopped answering. Counted as down at {clock(noticed_at)}, "
            f"after {minutes} minute{'s' if minutes != 1 else ''}."
        )
    if new_state == "away":
        return "Stopped answering."
    if device.state == "down" and previous_since is not None:
        return f"Back up. It was down for {length(starts_at - previous_since)}."
    return "Answering again."


def _change_state(
    session: Session,
    device: Device,
    new_state: str,
    starts_at: datetime,
    noticed_at: datetime,
    settings: NetworkSettings,
    kind: str = "state_changed",
    detail: str | None = None,
) -> StateChange:
    open_period = session.scalar(
        select(StatePeriod).where(
            StatePeriod.device_id == device.id, StatePeriod.ended_at.is_(None)
        )
    )
    previous_since = None
    if open_period is not None:
        previous_since = open_period.started_at
        starts_at = max(starts_at, open_period.started_at)
        open_period.ended_at = starts_at
        session.flush()
    session.add(StatePeriod(device_id=device.id, state=new_state, started_at=starts_at))
    entry = Activity(
        at=noticed_at,
        kind=kind,
        device_id=device.id,
        detail=detail
        or _state_detail(device, new_state, starts_at, previous_since, noticed_at, settings),
        source="monitor",
        before={"state": device.state},
        after={"state": new_state, "since": starts_at.isoformat()},
    )
    session.add(entry)
    session.flush()
    device.state = new_state
    return StateChange(entry, starts_at, previous_since)


def down_after(device: Device, settings: NetworkSettings) -> timedelta:
    minutes = device.down_after_minutes or settings.down_after_minutes
    return timedelta(minutes=minutes)


def _new_device(
    session: Session, host: Host, settings: NetworkSettings, now: datetime
) -> tuple[Device, Activity]:
    watched = settings.watch_new_devices
    state = "up" if watched else "online"
    device = Device(
        review_state="new",
        watched=watched,
        first_seen_at=now,
        last_seen_at=now,
        state=state,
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
        first_seen_at=now,
        last_seen_at=now,
    )
    session.add(address)
    session.flush()
    session.add(
        IpHistory(
            address_id=address.id, ip_address=host.ip_address, first_seen_at=now, last_seen_at=now
        )
    )
    session.add(StatePeriod(device_id=device.id, state=state, started_at=now))
    entry = Activity(
        at=now,
        kind="device_new",
        device_id=device.id,
        detail=(
            f"A new device joined. Maker: {host.maker or 'Unknown'}. "
            f"Reports itself as {host.reported_name or 'Unknown'}. "
            f"IP address {host.ip_address}."
        ),
        source="monitor",
        after={
            "hardware_address": host.hardware_address,
            "ip_address": str(host.ip_address),
            "watched": watched,
        },
    )
    session.add(entry)
    session.flush()
    return device, entry


def _seen_again(session: Session, address: Address, host: Host, now: datetime) -> None:
    current = session.scalar(
        select(IpHistory)
        .where(IpHistory.address_id == address.id, IpHistory.ip_address == address.ip_address)
        .order_by(IpHistory.first_seen_at.desc())
        .limit(1)
    )
    if IPv4Address(address.ip_address) == host.ip_address:
        if current is not None:
            current.last_seen_at = now
    else:
        before = str(address.ip_address)
        session.add(
            IpHistory(
                address_id=address.id,
                ip_address=host.ip_address,
                first_seen_at=now,
                last_seen_at=now,
            )
        )
        device = session.get_one(Device, address.device_id)
        session.add(
            Activity(
                at=now,
                kind="ip_changed",
                device_id=address.device_id,
                detail=(
                    f"{display_name(device)} changed IP address from {before} to {host.ip_address}."
                ),
                source="monitor",
                before={"ip_address": before, "hardware_address": address.hardware_address},
                after={
                    "ip_address": str(host.ip_address),
                    "hardware_address": address.hardware_address,
                },
            )
        )
        address.ip_address = host.ip_address
    address.last_seen_at = now
    address.updated_at = now
    # The monitor's own observations follow the network; Chris's name is a different field.
    if host.maker is not None:
        address.maker = host.maker
    if host.reported_name is not None:
        address.reported_name = host.reported_name


@dataclass(frozen=True)
class CheckSummary:
    check_id: UUID
    outcome: str
    devices_answering: int
    new_devices: int


def _restart_to_summarize(session: Session) -> tuple[NoDataPeriod, Activity] | None:
    """The monitor-off period that ended after the last ok check, with its Activity entry.

    The first ok check after it finds what changed while the monitor was off (R21).
    """
    period = session.scalar(
        select(NoDataPeriod)
        .where(NoDataPeriod.reason == "monitor_off", NoDataPeriod.ended_at.is_not(None))
        .order_by(NoDataPeriod.ended_at.desc())
        .limit(1)
    )
    if period is None or period.ended_at is None:
        return None
    last_ok = session.scalar(select(func.max(Check.started_at)).where(Check.outcome == "ok"))
    if last_ok is None or last_ok >= period.ended_at:
        return None
    entry = session.scalar(
        select(Activity).where(Activity.no_data_period_id == period.id, Activity.kind == "no_data")
    )
    return (period, entry) if entry is not None else None


SUMMARY_WORDS = {"up": "back up", "online": "back online", "away": "away", "down": "down"}


def run_check(
    session: Session,
    scan: ScanResult,
    now: datetime,
    started_at: datetime | None = None,
    notifier: Notifier | None = None,
) -> CheckSummary:
    """Record one check whose scan started at `started_at` (default `now`) and ended `now`,
    and send the alerts it raises through `notifier` (default: ntfy over HTTPS)."""
    settings = read_settings(session).values
    if settings.network_range is None:
        raise RangeNotConfirmed
    network = IPv4Network(settings.network_range)
    started_at = started_at or now
    state = monitor_state(session)
    state.last_check_started_at = started_at
    state.last_check_finished_at = now
    state.heartbeat_at = now
    state.updated_at = now
    notifier = notifier or default_notifier()
    # The first check after quiet hours end posts the held alerts in one summary (R54).
    send_quiet_hours_summary(session, settings, notifier, now)

    if not scan.gateway_answered:
        open_no_data(session, "gateway_silent", started_at)
        return _finish(session, network, started_at, now, "gateway_silent", 0, 0)
    close_no_data(session, "gateway_silent", started_at)

    first_scan = not session.scalar(select(exists().where(Check.outcome == "ok")))
    restart = None if first_scan else _restart_to_summarize(session)
    rules = AlertRules(
        settings=settings,
        notifier=notifier,
        first_scan=first_scan,
        after_restart=restart is not None,
        observed_at=started_at,
    )
    changes: list[str] = []

    addresses = {a.hardware_address: a for a in session.scalars(select(Address))}
    answered: dict[UUID, Host] = {}
    new_devices = 0
    for host in {h.hardware_address: h for h in scan.hosts}.values():
        address = addresses.get(host.hardware_address)
        if address is None:
            device, entry = _new_device(session, host, settings, now)
            new_devices += 1
            alert_new_device(
                session,
                rules,
                device,
                entry,
                host.maker,
                host.reported_name,
                str(host.ip_address),
                now,
            )
            changes.append(f"a new device joined at {host.ip_address}")
        else:
            _seen_again(session, address, host, now)
            device = session.get_one(Device, address.device_id)
        answered[device.id] = host

    for device in session.scalars(select(Device).order_by(Device.first_seen_at)):
        was = device.state
        if device.id in answered:
            away_for = now - device.last_seen_at
            device.last_seen_at = now
            device.first_missed_at = None
            target = "up" if device.watched else "online"
            if was != target:
                ip = str(answered[device.id].ip_address)
                rejoin = (
                    device.review_state == "not_recognized"
                    and not device.watched
                    and away_for > down_after(device, settings)
                )
                if rejoin:
                    change = _change_state(
                        session,
                        device,
                        target,
                        now,
                        now,
                        settings,
                        kind="device_rejoined",
                        detail=f"A device you marked Not recognized rejoined at {ip}.",
                    )
                    alert_rejoin(session, rules, device, change.entry, ip, away_for, now)
                else:
                    change = _change_state(session, device, target, now, now, settings)
                    if was == "down" and change.previous_since is not None:
                        alert_up(session, rules, device, change.entry, change.previous_since, now)
                changes.append(f"{display_name(device)} was {SUMMARY_WORDS[target]}")
        elif device.watched:
            if was == "down":
                continue
            if device.first_missed_at is None:
                device.first_missed_at = now
            elif now - device.last_seen_at > down_after(device, settings):
                change = _change_state(
                    session, device, "down", device.first_missed_at, now, settings
                )
                alert_down(session, rules, device, change.entry, change.starts_at, now)
                changes.append(f"{display_name(device)} was down")
        elif was != "away":
            device.first_missed_at = device.first_missed_at or now
            _change_state(session, device, "away", now, now, settings)
            changes.append(f"{display_name(device)} was away")
        device.updated_at = now

    if restart is not None:
        period, entry = restart
        assert period.ended_at is not None
        restart_summary(session, entry, period.ended_at - period.started_at, changes, now)
    if first_scan:
        first_scan_message(session, new_devices, now)

    return _finish(session, network, started_at, now, "ok", len(answered), new_devices)


def _finish(
    session: Session,
    network: IPv4Network,
    started_at: datetime,
    now: datetime,
    outcome: str,
    answering: int,
    new_devices: int,
) -> CheckSummary:
    check = Check(
        network_range=str(network),
        started_at=started_at,
        finished_at=now,
        devices_answering=answering,
        outcome=outcome,
    )
    session.add(check)
    session.flush()
    return CheckSummary(check.id, outcome, answering, new_devices)
