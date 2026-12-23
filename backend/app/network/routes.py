"""Monitor status for the header (R9) and the first-run range confirmation (R1)."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session

from app.auth.deps import current_account
from app.db import get_session
from app.network.checks import monitor_state
from app.network.monitor import heartbeat_gap
from app.network.settings import (
    NetworkSettingsUpdate,
    read_settings,
    update_settings,
    validate_range,
)


class MonitorStatus(BaseModel):
    # waiting_for_range until the range is confirmed; not_checking when the heartbeat is stale.
    status: Literal["waiting_for_range", "checking", "not_checking"]
    range_found: str | None
    network_range: str | None
    check_interval_seconds: int
    last_check_finished_at: datetime | None
    seconds_since_last_check: int | None


class RangeConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    network_range: str

    @field_validator("network_range")
    @classmethod
    def _valid(cls, value: str) -> str:
        return validate_range(value.strip())


class RangeAlreadyConfirmed(Exception):
    pass


def read_monitor_status(session: Session, now: datetime) -> MonitorStatus:
    settings = read_settings(session).values
    state = monitor_state(session)
    finished = state.last_check_finished_at
    alive = state.heartbeat_at is not None and now - state.heartbeat_at <= heartbeat_gap(
        settings.check_interval_seconds
    )
    if settings.network_range is None:
        word: Literal["waiting_for_range", "checking", "not_checking"] = "waiting_for_range"
    else:
        word = "checking" if alive else "not_checking"
    return MonitorStatus(
        status=word,
        range_found=state.range_found,
        network_range=settings.network_range,
        check_interval_seconds=settings.check_interval_seconds,
        last_check_finished_at=finished,
        seconds_since_last_check=(
            max(0, int((now - finished).total_seconds())) if finished is not None else None
        ),
    )


def confirm_range(session: Session, network_range: str, now: datetime) -> MonitorStatus:
    """Set the range the monitor scans. Only once: later changes are made in Settings."""
    if read_settings(session).values.network_range is not None:
        raise RangeAlreadyConfirmed
    update_settings(session, NetworkSettingsUpdate(network_range=network_range), now)
    state = monitor_state(session)
    state.range_confirmed_at = now
    state.updated_at = now
    session.flush()
    return read_monitor_status(session, now)


router = APIRouter(
    prefix="/api/v1/network", tags=["network"], dependencies=[Depends(current_account)]
)


@router.get("/monitor")
def get_monitor(session: Session = Depends(get_session)) -> MonitorStatus:
    return read_monitor_status(session, datetime.now(UTC))


@router.post("/range/confirm")
def post_range_confirm(
    body: RangeConfirm, session: Session = Depends(get_session)
) -> MonitorStatus:
    try:
        return confirm_range(session, body.network_range, datetime.now(UTC))
    except RangeAlreadyConfirmed as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The range is already confirmed; change it in Settings"
        ) from error
