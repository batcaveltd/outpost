"""Network routes: monitor status for the header (R9), the first-run range confirmation (R1),
and the overview, device and Review routes that call `devices.py` and `review.py`."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy.orm import Session

from app.auth.deps import current_account
from app.db import get_session
from app.discord.client import DiscordClient
from app.discord.routes import get_discord_client
from app.discord.unreachable import unreachable_since
from app.network.activity import (
    PAGE_MAX,
    ActivityFilter,
    ActivityPage,
    AlertNotFound,
    AlertNotSent,
    AlertRead,
    alert_read,
    list_activity,
    mark_false_alarm,
)
from app.network.alerts import SendTestResults, default_notifier, send_test_alert
from app.network.checks import monitor_state
from app.network.devices import (
    DeviceConflict,
    DeviceDetail,
    DeviceFilter,
    DeviceInvalid,
    DeviceList,
    DeviceNotFound,
    DeviceUpdate,
    MuteRequest,
    Overview,
    list_devices,
    mute_device,
    read_device,
    read_overview,
    remove_device,
    update_device,
)
from app.network.measures import Measures, read_measures
from app.network.monitor import heartbeat_gap
from app.network.notifier import Notifier
from app.network.review import (
    KeepRequest,
    MergeRequest,
    ReviewList,
    keep_devices,
    mark_not_recognized,
    merge_device,
    read_review,
)
from app.network.settings import (
    NetworkSettingsUpdate,
    read_settings,
    update_settings,
    validate_range,
)
from app.network.undo import (
    UndoNotFound,
    UndoResult,
    UndoUnavailable,
    record_undo_in_chat,
    undo_change,
)


class MonitorStatus(BaseModel):
    # waiting_for_range until the range is confirmed; not_checking when the heartbeat is stale.
    status: Literal["waiting_for_range", "checking", "not_checking"]
    range_found: str | None
    network_range: str | None
    check_interval_seconds: int
    last_check_finished_at: datetime | None
    seconds_since_last_check: int | None
    # Since when Discord has not been reachable, for the notice under the header
    # (PRD-0002 R50); null while it is, or while Discord is not connected.
    discord_unreachable_since: datetime | None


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
        discord_unreachable_since=unreachable_since(session),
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


# --- Overview, devices and Review (work order C) ---------------------------------------------


@contextmanager
def device_errors() -> Iterator[None]:
    """Map the device services' domain exceptions to status codes."""
    try:
        yield
    except DeviceNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such device") from error
    except DeviceConflict as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    except DeviceInvalid as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error


def time_zone(tz: str = Query("UTC", max_length=64)) -> ZoneInfo:
    """The browser's time zone, which decides where "today" starts (R15)."""
    try:
        return ZoneInfo(tz)
    except (ZoneInfoNotFoundError, ValueError) as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown time zone: {tz}"
        ) from error


@router.get("/overview")
def get_overview(
    tz: ZoneInfo = Depends(time_zone), session: Session = Depends(get_session)
) -> Overview:
    return read_overview(session, datetime.now(UTC), tz)


@router.get("/devices")
def get_devices(
    device_filter: DeviceFilter = Query("all", alias="filter"),
    q: str = Query("", max_length=100),
    session: Session = Depends(get_session),
) -> DeviceList:
    return list_devices(session, datetime.now(UTC), device_filter, q)


@router.get("/devices/{device_id}")
def get_device_page(device_id: UUID, session: Session = Depends(get_session)) -> DeviceDetail:
    with device_errors():
        return read_device(session, device_id, datetime.now(UTC))


@router.patch("/devices/{device_id}")
def patch_device(
    device_id: UUID, body: DeviceUpdate, session: Session = Depends(get_session)
) -> DeviceDetail:
    with device_errors():
        return update_device(session, device_id, body, datetime.now(UTC), "web")


@router.delete("/devices/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(device_id: UUID, session: Session = Depends(get_session)) -> None:
    with device_errors():
        remove_device(session, device_id, datetime.now(UTC), "web")


@router.post("/devices/{device_id}/mute")
def post_mute(
    device_id: UUID, body: MuteRequest, session: Session = Depends(get_session)
) -> DeviceDetail:
    with device_errors():
        return mute_device(session, device_id, body.minutes, datetime.now(UTC), "web")


@router.get("/review")
def get_review(session: Session = Depends(get_session)) -> ReviewList:
    return read_review(session)


@router.post("/review/keep")
def post_keep(body: KeepRequest, session: Session = Depends(get_session)) -> ReviewList:
    with device_errors():
        return keep_devices(session, body, datetime.now(UTC), "web")


@router.post("/devices/{device_id}/merge")
def post_merge(
    device_id: UUID, body: MergeRequest, session: Session = Depends(get_session)
) -> ReviewList:
    with device_errors():
        return merge_device(session, device_id, body.into_device_id, datetime.now(UTC), "web")


@router.post("/devices/{device_id}/not-recognized")
def post_not_recognized(device_id: UUID, session: Session = Depends(get_session)) -> ReviewList:
    with device_errors():
        return mark_not_recognized(session, device_id, datetime.now(UTC), "web")


# --- Activity and alerts (work order D) ------------------------------------------------------


@router.get("/activity")
def get_activity(
    activity_filter: ActivityFilter = Query("all", alias="kind"),
    device_id: UUID | None = Query(None, alias="device"),
    limit: int = Query(50, ge=1, le=PAGE_MAX),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
) -> ActivityPage:
    with device_errors():
        return list_activity(session, activity_filter, device_id, limit, offset)


class UndoRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Where Chris pressed Undo: its Activity entry (web) or the change's message in chat.
    # Discord's Undo arrives over the Gateway, never through this route.
    source: Literal["web", "chat"] = "web"


@router.post("/activity/{activity_id}/undo")
def post_undo(
    activity_id: UUID,
    body: UndoRequest | None = None,
    session: Session = Depends(get_session),
) -> UndoResult:
    source = body.source if body is not None else "web"
    try:
        result = undo_change(session, activity_id, datetime.now(UTC), source)
    except UndoNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such change") from error
    except UndoUnavailable as error:
        raise HTTPException(status.HTTP_409_CONFLICT, error.reason) from error
    if source == "chat":
        record_undo_in_chat(session, result, datetime.now(UTC))
    return result


def get_notifier() -> Notifier:
    """The notification channel; tests override this with a stub at the HTTP boundary."""
    return default_notifier()


class TestAlertRead(AlertRead):
    """The test alert, with what happened in chat, in Discord and at ntfy (R18)."""

    results: SendTestResults


@router.post("/alerts/test", status_code=status.HTTP_201_CREATED)
def post_test_alert(
    session: Session = Depends(get_session),
    notifier: Notifier = Depends(get_notifier),
    discord: DiscordClient = Depends(get_discord_client),
) -> TestAlertRead:
    settings = read_settings(session).values
    alert, results = send_test_alert(session, settings, notifier, datetime.now(UTC), discord)
    return TestAlertRead(**alert_read(alert).model_dump(), results=results)


@router.get("/measures")
def get_measures(session: Session = Depends(get_session)) -> Measures:
    return read_measures(session, datetime.now(UTC))


@router.post("/alerts/{alert_id}/false-alarm")
def post_false_alarm(alert_id: UUID, session: Session = Depends(get_session)) -> AlertRead:
    try:
        return mark_false_alarm(session, alert_id, datetime.now(UTC), "web")
    except AlertNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such alert") from error
    except AlertNotSent as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "This alert was not sent, so it cannot be a false alarm"
        ) from error
