"""The Network module's Configuration values (PRD Configuration, mock 06).

Each value is one `network_settings` row, written the first time it changes. A key with no
row reads as its default with no change time.
"""

from datetime import UTC, datetime, time
from ipaddress import IPv4Network
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    field_validator,
    model_validator,
)
from sqlalchemy import DateTime, String, func, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.auth.deps import current_account
from app.db import Base, get_session


class NetworkSetting(Base):
    __tablename__ = "network_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def validate_range(value: str) -> str:
    """An IPv4 range the monitor may scan: a network address with a /16 to /30 prefix."""
    try:
        network = IPv4Network(value, strict=True)
    except ValueError as error:
        raise ValueError("Use an IPv4 range such as 192.168.1.0/24") from error
    if not 16 <= network.prefixlen <= 30:
        raise ValueError("The range must be between /16 and /30")
    return str(network)


class QuietHours(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start: time
    end: time

    @model_validator(mode="after")
    def _not_empty(self) -> QuietHours:
        if self.start == self.end:
            raise ValueError("Quiet hours must start and end at different times")
        return self


class DiscordMentions(BaseModel):
    """Which messages in the Discord channel mention the linked account (R14)."""

    model_config = ConfigDict(extra="forbid")

    # Down alerts and the combined repeated-outage alert.
    down: StrictBool = True
    # New-device alerts and Not recognized rejoin alerts.
    new_devices: StrictBool = True
    up: StrictBool = False
    daily_summary: StrictBool = False


class NetworkSettings(BaseModel):
    """Every value with its default. Validation here is what a PUT is checked against."""

    model_config = ConfigDict(extra="forbid")

    # Null until the range found at first start is confirmed (work order B).
    network_range: str | None = None
    check_interval_seconds: StrictInt = Field(60, ge=15, le=3600)
    down_after_minutes: StrictInt = Field(3, ge=1, le=1440)
    # Outages per device in a rolling 60 minutes before alerts are combined.
    repeated_outage_limit: StrictInt = Field(3, ge=1, le=60)
    watch_new_devices: StrictBool = False
    alert_on_not_recognized_rejoin: StrictBool = True
    phone_notifications: StrictBool = True
    ntfy_topic_url: str | None = None
    quiet_hours: QuietHours | None = None
    chat_enabled: StrictBool = True
    retention_months: StrictInt = Field(12, ge=1, le=120)
    # Discord (PLAN-0002 work order B). Nothing is posted while Discord is not connected (R7).
    discord_alerts: StrictBool = True
    discord_mentions: DiscordMentions = Field(default_factory=DiscordMentions)
    discord_show_addresses: StrictBool = True
    # The daily summary of the day before (work order F, R42, R46), at this time in `TZ`.
    daily_summary_enabled: StrictBool = True
    daily_summary_time: time = time(8, 0)

    @field_validator("network_range")
    @classmethod
    def _ipv4_range(cls, value: str | None) -> str | None:
        return None if value is None else validate_range(value)

    @field_validator("ntfy_topic_url")
    @classmethod
    def _https_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.hostname or len(value) > 2048:
            raise ValueError("Use an https:// ntfy topic URL, such as https://ntfy.sh/your-topic")
        return value


class NetworkSettingsUpdate(NetworkSettings):
    """A PUT body: any subset of the values. Only the keys sent are changed."""


class NetworkSettingsRead(BaseModel):
    values: NetworkSettings
    # When each value last changed; null while it is still the default.
    changed_at: dict[str, datetime | None]


def read_settings(session: Session) -> NetworkSettingsRead:
    rows = {row.key: row for row in session.scalars(select(NetworkSetting))}
    known = NetworkSettings.model_fields
    values = NetworkSettings.model_validate({k: r.value for k, r in rows.items() if k in known})
    changed_at = {key: rows[key].changed_at if key in rows else None for key in known}
    return NetworkSettingsRead(values=values, changed_at=changed_at)


def update_settings(
    session: Session, update: NetworkSettingsUpdate, now: datetime
) -> NetworkSettingsRead:
    current = read_settings(session).values.model_dump(mode="json")
    sent = update.model_dump(mode="json", include=update.model_fields_set)
    for key, value in sent.items():
        if current[key] == value:
            continue
        statement = insert(NetworkSetting).values(key=key, value=value, changed_at=now)
        session.execute(
            statement.on_conflict_do_update(
                index_elements=[NetworkSetting.key],
                set_={"value": statement.excluded.value, "changed_at": now},
            )
        )
    session.flush()
    session.expire_all()
    return read_settings(session)


router = APIRouter(
    prefix="/api/v1/network", tags=["network"], dependencies=[Depends(current_account)]
)


@router.get("/settings")
def get_network_settings(session: Session = Depends(get_session)) -> NetworkSettingsRead:
    return read_settings(session)


@router.put("/settings")
def put_network_settings(
    body: NetworkSettingsUpdate, session: Session = Depends(get_session)
) -> NetworkSettingsRead:
    return update_settings(session, body, datetime.now(UTC))
