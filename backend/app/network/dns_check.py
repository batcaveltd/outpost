"""The DNS check (PRD-0003 R11 to R30): what each check's answers mean, and the alerts.

`run_dns_check` runs after a device check in which the router answered. The rules:

- Working needs both answers. The server not answering is `not_answering`; only internet
  names failing is `internet_failing` (R15).
- DNS counts as failing after the set number of failed checks in a row, however each of them
  failed, and as working again at the first check that passes (R16). Once failing, it changes
  to the other way of failing after the same number of checks in a row that failed that way.
- A gap, while the monitor was off or the router silent, is No data (R17): failed checks
  before it are forgotten unless DNS already counted as failing.
- An alert is sent when it starts failing, when the way it fails changes, and when it works
  again (R24). More than the repeated-outage limit in 60 minutes are combined, as for a
  device (R25). They can be muted (R26).

The settings are read before asking and again, locked, before recording. If they changed in
between, the answers are about something else and are dropped.
"""

import logging
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.discord.outbox import queue_dns_end
from app.network.alerts import (
    REPEAT_WINDOW,
    AlertRules,
    default_notifier,
    retry_unsent,
    send_alert,
)
from app.network.devices import Source, record_change
from app.network.dns_query import DnsResult
from app.network.dns_state import STATE_TITLES, dns_state, open_failure, server_device
from app.network.integrations import DnsConfig, dns_config, note_dns_state
from app.network.models import Activity, Alert, DnsPeriod, DnsState, NoDataPeriod
from app.network.notifier import Notifier
from app.network.settings import NetworkSettings, read_settings
from app.network.words import clock, clock_on, length

log = logging.getLogger(__name__)

type Probe = Callable[[str, str], DnsResult]


def _gap(settings: NetworkSettings) -> timedelta:
    """A result older than this is not the latest check's: there was no data since."""
    return timedelta(seconds=3 * settings.check_interval_seconds + 30)


def run_dns_check(
    session: Session,
    probe: Probe,
    clock_now: Callable[[], datetime],
    notifier: Notifier | None = None,
) -> str | None:
    """Ask the owner's DNS server, record what it said and send the alerts it raises.
    Returns the state, or None while the check is off."""
    notifier = notifier or default_notifier()
    settings = read_settings(session).values
    retry_unsent(session, settings, notifier, clock_now())
    config = dns_config(session)
    if config is None:
        return None
    asked_at = clock_now()
    result = probe(config.server, config.internet_name)
    if dns_config(session, lock=True) != config:
        return None
    rules = AlertRules(settings=settings, notifier=notifier, observed_at=asked_at)
    return record_result(session, config, result, rules, asked_at, clock_now())


def record_result(
    session: Session,
    config: DnsConfig,
    result: DnsResult,
    rules: AlertRules,
    asked_at: datetime,
    now: datetime,
) -> str | None:
    row = dns_state(session)
    if row.checked_at is not None and asked_at - row.checked_at > _gap(rules.settings):
        _forget_failed_checks(row)
    row.checked_at = asked_at
    row.server_ms, row.internet_ms = result.server_ms, result.internet_ms
    if result.server_ms is not None:
        row.server_failing_since = None
    else:
        row.server_failing_since = row.server_failing_since or asked_at
    if result.internet_ms is not None:
        row.internet_failing_since = None
    else:
        row.internet_failing_since = row.internet_failing_since or asked_at

    if result.server_ms is not None and result.internet_ms is not None:
        was_failing = row.state is not None and row.state != "working"
        _forget_failed_checks(row)
        row.state = "working"
        if was_failing:
            _works_again(session, rules, asked_at, now)
    else:
        kind = "not_answering" if result.server_ms is None else "internet_failing"
        row.failed_checks += 1
        if row.failing_kind == kind:
            row.failing_kind_checks += 1
        else:
            row.failing_kind, row.failing_kind_since = kind, asked_at
            row.failing_kind_checks = 1
        already = row.state is not None and row.state != "working"
        enough = row.failing_kind_checks if already else row.failed_checks
        if row.state != kind and enough >= config.failed_checks:
            _fails(session, rules, config, row, kind, now)
    row.updated_at = now
    failure = open_failure(session)
    note_dns_state(session, row.state, failure.failing_from if failure else None, asked_at)
    session.flush()
    return row.state


def _forget_failed_checks(row: DnsState) -> None:
    row.failed_checks = row.failing_kind_checks = 0
    row.failing_kind = row.failing_kind_since = None
    if row.state is None or row.state == "working":
        row.server_failing_since = row.internet_failing_since = None


def _failures_in_window(session: Session, now: datetime) -> int:
    """How many times DNS stopped working in the last 60 minutes. A change in the way it
    fails is the same time."""
    return (
        session.scalar(
            select(func.count(DnsPeriod.failing_from.distinct())).where(
                DnsPeriod.failing_from > now - REPEAT_WINDOW
            )
        )
        or 0
    )


def _over_limit(count: int, limit: int) -> str:
    return (
        f"No alert. DNS failed {count} times in the last 60 minutes; alerts for it are "
        f"combined until that is back at {limit}."
    )


def _muted(row: DnsState, now: datetime) -> str | None:
    if row.muted_until is None or row.muted_until <= now:
        return None
    return f"No alert. Muted until {clock_on(row.muted_until, now)}."


def _what_to_check(session: Session, config: DnsConfig, kind: str) -> str:
    if kind == "internet_failing":
        return (
            "The DNS server still answers, so check the internet connection or the DNS "
            "service it forwards to."
        )
    device = server_device(session, config.server)
    if device is None:
        return "Check the DNS server."
    if device.answers:
        return (
            f"{device.name} still answers on the network, so its DNS service has probably stopped."
        )
    return f"{device.name} does not answer on the network either."


def _fails(
    session: Session,
    rules: AlertRules,
    config: DnsConfig,
    row: DnsState,
    kind: str,
    now: datetime,
) -> None:
    before = row.state
    failure = open_failure(session)
    since = row.failing_kind_since or now
    if failure is not None:
        # It was failing already, in the other way.
        since = max(since, failure.started_at)
        failing_from = failure.failing_from
        failure.ended_at = since
        session.flush()
    else:
        # Internet names fail in both ways, so this is when the first failed check was.
        failing_from = min(row.internet_failing_since or since, since)
        since = failing_from
    session.add(DnsPeriod(state=kind, started_at=since, failing_from=failing_from))
    row.state = kind
    advice = _what_to_check(session, config, kind)
    entry = Activity(
        at=now,
        kind="dns_changed",
        detail=f"{STATE_TITLES[kind]}, since {clock_on(since, now)}. {advice}",
        source="monitor",
        before={"state": before},
        after={"state": kind, "since": since.isoformat()},
    )
    session.add(entry)
    session.flush()
    limit = rules.settings.repeated_outage_limit
    count = _failures_in_window(session, now)
    reason = _muted(row, now)
    text = f"{STATE_TITLES[kind]}. It started at {clock_on(since, now)}. {advice}"
    alert_kind, combined = "dns_failing", None
    if count > limit:
        if count - 1 > limit or failing_from != since:
            reason = reason or _over_limit(count, limit)
        else:
            alert_kind, combined = "repeated", count
            text = (
                f"DNS has failed {count} times in the last 60 minutes. {STATE_TITLES[kind]} since "
                f"{clock(since)}. No separate alerts for it until that is back at {limit}."
            )
    send_alert(
        session,
        rules,
        entry,
        alert_kind,
        text,
        now,
        now,
        reason_not_sent=reason,
        combined_count=combined,
        retry=True,
    )


def _works_again(session: Session, rules: AlertRules, at: datetime, now: datetime) -> None:
    row = dns_state(session)
    failure = open_failure(session)
    if failure is None:
        return
    failure.ended_at = max(at, failure.started_at)
    session.flush()
    lasted = length(failure.ended_at - failure.failing_from)
    was_off = _no_data_during(session, failure.failing_from, failure.ended_at)
    gap = " There was no data for part of that time." if was_off else ""
    entry = Activity(
        at=now,
        kind="dns_changed",
        detail=f"DNS is working again. It was not working for {lasted}.{gap}",
        source="monitor",
        before={"state": failure.state},
        after={"state": "working", "since": failure.ended_at.isoformat()},
    )
    session.add(entry)
    session.flush()
    limit = rules.settings.repeated_outage_limit
    count = _failures_in_window(session, now)
    reason = _muted(row, now)
    if count > limit:
        reason = reason or _over_limit(count, limit)
    alert = send_alert(
        session,
        rules,
        entry,
        "dns_working",
        f"DNS is working again. It was not working for {lasted}, from "
        f"{clock_on(failure.failing_from, now)}.{gap}",
        now,
        now,
        reason_not_sent=reason,
        retry=True,
    )
    queue_dns_end(session, failure.failing_from, alert)


def _no_data_during(session: Session, start: datetime, end: datetime) -> bool:
    return (
        session.scalar(
            select(NoDataPeriod.id)
            .where(
                NoDataPeriod.started_at < end,
                func.coalesce(NoDataPeriod.ended_at, end) > start,
            )
            .limit(1)
        )
        is not None
    )


# --- The card and muting ---------------------------------------------------------------------


class DnsQuestion(BaseModel):
    """One question's latest result: how long the answer took, or since when it has failed."""

    milliseconds: int | None
    failing_since: datetime | None


class DnsServerDevice(BaseModel):
    id: str
    name: str
    answers: bool


class DnsCard(BaseModel):
    """DNS on Overview (R18 to R22)."""

    # `waiting` until enough checks have run; `no_data` when the latest check is old.
    state: Literal["waiting", "working", "internet_failing", "not_answering", "no_data"]
    failing_since: datetime | None
    checked_at: datetime | None
    server: DnsQuestion
    internet: DnsQuestion
    device: DnsServerDevice | None
    page_url: str | None
    muted_until: datetime | None


def read_dns_card(session: Session, now: datetime) -> DnsCard | None:
    """None while the check is off, so Overview shows nothing about it (R2)."""
    config = dns_config(session)
    if config is None:
        return None
    row = dns_state(session)
    silent = session.scalar(select(NoDataPeriod.id).where(NoDataPeriod.ended_at.is_(None)))
    if row.checked_at is None:
        state = "waiting"
    elif silent is not None or now - row.checked_at > _gap(read_settings(session).values):
        state = "no_data"
    else:
        state = row.state or "waiting"
    failure = open_failure(session)
    device = server_device(session, config.server)
    return DnsCard(
        state=state,
        failing_since=failure.failing_from if failure is not None else None,
        checked_at=row.checked_at,
        server=DnsQuestion(milliseconds=row.server_ms, failing_since=row.server_failing_since),
        internet=DnsQuestion(
            milliseconds=row.internet_ms, failing_since=row.internet_failing_since
        ),
        device=(
            DnsServerDevice(id=str(device.id), name=device.name, answers=device.answers)
            if device is not None
            else None
        ),
        page_url=config.page_url,
        muted_until=row.muted_until if row.muted_until and row.muted_until > now else None,
    )


class DnsOff(Exception):
    """The DNS check is off, so there is nothing to mute."""


def mute_dns(
    session: Session, minutes: int, now: datetime, source: Source, alert: Alert | None = None
) -> DnsState:
    """Mute DNS alerts for `minutes` from now, or end the mute with 0 (R26)."""
    if dns_config(session) is None:
        raise DnsOff
    row = dns_state(session)
    before = row.muted_until if row.muted_until and row.muted_until > now else None
    row.muted_until = now + timedelta(minutes=minutes) if minutes else None
    row.updated_at = now
    until = row.muted_until
    record_change(
        session,
        None,
        "dns_muted",
        f"DNS: alerts muted until {clock_on(until, now)}." if until else "DNS: alerts unmuted.",
        {"muted_until": before.isoformat() if before else None},
        {"muted_until": until.isoformat() if until else None},
        now,
        source,
        alert.id if alert is not None else None,
    )
    return row
