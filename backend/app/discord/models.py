"""The Discord module's records. Migration `0009` creates `network_discord_connection`, `0010`
`network_discord_messages` and `0011` `network_discord_unreachable_periods`; `0013` adds the
chat kinds; `0014` adds `network_daily_summaries`. The invariants below are mirrored there."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

# What a Discord message is about. `alert` and `test` carry an alert; `restart_summary` the
# chat message it repeats; `no_data` the period; `quiet_summary` lists the alerts posted
# without a notification during quiet hours (R16); `catch_up` lists the messages held while
# Discord could not be reached (R48); `chat_reply` the answer (a chat message) to a question
# asked in the channel (R32); `chat_notice` a fixed reply kept only in `body`: chat is off or
# the model did not answer (R40, R41); `daily_summary` the summary of the day before (R42).
MESSAGE_KINDS = (
    "alert",
    "test",
    "restart_summary",
    "no_data",
    "quiet_summary",
    "catch_up",
    "chat_reply",
    "chat_notice",
    "daily_summary",
)
# Rows that answer the owner in the channel. They are posted whatever the alerts switch says
# and are not held while Discord cannot be reached.
CHAT_KINDS = ("chat_reply", "chat_notice")
# What a daily summary became in Discord (R54, R58): `posted_late` after Discord could not
# be reached at its time; `skipped` when the next one was due first, or Discord refused it.
SUMMARY_STATUSES = ("pending", "posted", "posted_late", "skipped")
# `held`: queued while Discord could not be reached; `caught_up`: listed in the catch-up.
MESSAGE_STATUSES = ("pending", "posted", "held", "caught_up", "failed", "skipped")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class DiscordConnection(Base):
    """The one Discord connection of this instance (R1 to R3). No row means not connected;
    Disconnect deletes the row (R6).

    The row is filled in steps: the secret, then the server and channel, then the linked
    account. It is connected once all three are set, and `connected_at` says since when.
    """

    __tablename__ = "network_discord_connection"
    __table_args__ = (
        UniqueConstraint("singleton", name="network_discord_connection_singleton_key"),
        CheckConstraint("singleton", name="network_discord_connection_singleton_true"),
        CheckConstraint(
            "(server_id IS NULL) = (server_name IS NULL)",
            name="network_discord_connection_server_named",
        ),
        CheckConstraint(
            "(channel_id IS NULL) = (channel_name IS NULL)"
            " AND (channel_id IS NULL) = (web_url IS NULL)"
            " AND (channel_id IS NULL OR server_id IS NOT NULL)",
            name="network_discord_connection_channel_in_server",
        ),
        CheckConstraint(
            "(account_id IS NULL) = (account_name IS NULL)"
            " AND (account_id IS NULL) = (connected_at IS NULL)"
            " AND (account_id IS NULL OR channel_id IS NOT NULL)",
            name="network_discord_connection_account_after_channel",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    singleton: Mapped[bool] = mapped_column(default=True, server_default=true())
    # The bot token, as plain text on the home machine (PLAN-0002 Q4). Never returned or logged.
    bot_token: Mapped[str] = mapped_column(Text)
    token_saved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    server_id: Mapped[str | None] = mapped_column(String(32))
    server_name: Mapped[str | None] = mapped_column(String(100))
    channel_id: Mapped[str | None] = mapped_column(String(32))
    channel_name: Mapped[str | None] = mapped_column(String(100))
    # The browser's origin when the channel was chosen: the base of Open in Outpost links.
    web_url: Mapped[str | None] = mapped_column(String(2048))
    account_id: Mapped[str | None] = mapped_column(String(32))
    account_name: Mapped[str | None] = mapped_column(String(100))
    # The one-time code the owner posts in the channel to link their account; cleared by Link.
    link_code: Mapped[str | None] = mapped_column(String(16))
    connected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DiscordMessage(Base):
    """One message for the Discord channel: the outbox row a check writes beside the ntfy
    post, and what became of it (PLAN-0002 work order B).

    A check queues the row as `pending` in its own transaction; the `discord` service posts
    it, rendered from the records as they are then. Whether it mentions the linked account
    and whether it is posted without a notification are decided when it is queued. `id`
    orders the rows: every row a check writes shares one `queued_at`.
    """

    __tablename__ = "network_discord_messages"
    __table_args__ = (
        CheckConstraint(_in("kind", MESSAGE_KINDS), name="network_discord_messages_kind"),
        CheckConstraint(_in("status", MESSAGE_STATUSES), name="network_discord_messages_status"),
        CheckConstraint(
            "(kind IN ('alert', 'test')) = (alert_id IS NOT NULL)",
            name="network_discord_messages_alert",
        ),
        CheckConstraint(
            "(kind IN ('restart_summary', 'chat_reply')) = (chat_message_id IS NOT NULL)",
            name="network_discord_messages_chat_message",
        ),
        CheckConstraint(
            "(kind = 'chat_notice') = (body IS NOT NULL)", name="network_discord_messages_body"
        ),
        CheckConstraint(
            "(kind = 'no_data') = (no_data_period_id IS NOT NULL)",
            name="network_discord_messages_no_data_period",
        ),
        CheckConstraint(
            "(kind = 'daily_summary') = (daily_summary_id IS NOT NULL)",
            name="network_discord_messages_daily_summary",
        ),
        CheckConstraint(
            "(status = 'posted') = (posted_at IS NOT NULL)", name="network_discord_messages_posted"
        ),
        CheckConstraint(
            "discord_message_id IS NULL OR posted_at IS NOT NULL",
            name="network_discord_messages_id_if_posted",
        ),
        CheckConstraint(
            "NOT (silent AND mentioned)", name="network_discord_messages_silent_unmentioned"
        ),
        CheckConstraint(
            "summary_id IS NULL OR summary_id <> id", name="network_discord_messages_summary_other"
        ),
        UniqueConstraint("discord_message_id", name="network_discord_messages_discord_id_key"),
        Index(
            "ix_network_discord_messages_pending",
            "id",
            postgresql_where=text("status = 'pending'"),
        ),
        Index(
            "ix_network_discord_messages_edit_pending",
            "id",
            postgresql_where=text("edit_pending"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("network_alerts.id", ondelete="CASCADE"), index=True
    )
    chat_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), index=True
    )
    no_data_period_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("network_no_data_periods.id", ondelete="CASCADE"), index=True
    )
    daily_summary_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "network_daily_summaries.id",
            ondelete="CASCADE",
            name="network_discord_messages_daily_summary_id_fkey",
        ),
        index=True,
    )
    # The message this one replies to in the channel (work order C).
    reply_to_id: Mapped[int | None] = mapped_column(
        ForeignKey("network_discord_messages.id", ondelete="SET NULL"), index=True
    )
    # The summary that listed this message: the quiet-hours summary for an alert posted
    # without a notification (R16), or the catch-up for a held one (R48).
    summary_id: Mapped[int | None] = mapped_column(
        ForeignKey("network_discord_messages.id", ondelete="SET NULL"), index=True
    )
    # The period it was held in while Discord could not be reached; for `catch_up`, the
    # period it reports.
    unreachable_period_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "network_discord_unreachable_periods.id",
            ondelete="SET NULL",
            name="network_discord_messages_unreachable_period_id_fkey",
        ),
        index=True,
    )
    status: Mapped[str] = mapped_column(String(16))
    # Posted without a notification (Discord's suppress-notifications flag).
    silent: Mapped[bool] = mapped_column(default=False, server_default=false())
    mentioned: Mapped[bool] = mapped_column(default=False, server_default=false())
    # The posted message must be edited in Discord: its outage ended (R19).
    edit_pending: Mapped[bool] = mapped_column(default=False, server_default=false())
    discord_message_id: Mapped[str | None] = mapped_column(String(32))
    queued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # A `chat_notice`'s text.
    body: Mapped[str | None] = mapped_column(Text)
    # The Discord id of the owner's message a chat reply answers.
    in_reply_to: Mapped[str | None] = mapped_column(String(32))
    # Why it was not posted, in words Activity and Settings can show.
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DiscordUnreachablePeriod(Base):
    """A stretch when Outpost could not reach Discord (R47 to R50): a connection error, a
    timeout or a 5xx. Opened by the first failed call, closed when a probe gets an answer.
    At most one is open."""

    __tablename__ = "network_discord_unreachable_periods"
    __table_args__ = (
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="network_discord_unreachable_periods_order",
        ),
        Index(
            "network_discord_unreachable_periods_one_open",
            text("(ended_at IS NULL)"),
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DailySummary(Base):
    """The summary of one day, midnight to midnight in the home's time zone (R42 to R46, R58).

    The monitor writes it at the time in Settings, with its chat message and its Activity
    entry, while the summary is on and Discord is connected. What it says is kept as written:
    a summary posted late still says what it said when it was due.
    """

    __tablename__ = "network_daily_summaries"
    __table_args__ = (
        UniqueConstraint("day", name="network_daily_summaries_day_key"),
        CheckConstraint(_in("status", SUMMARY_STATUSES), name="network_daily_summaries_status"),
        CheckConstraint(
            "(status IN ('posted', 'posted_late')) = (posted_at IS NOT NULL)",
            name="network_daily_summaries_posted",
        ),
        CheckConstraint("waiting >= 0", name="network_daily_summaries_waiting"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # The day it covers.
    day: Mapped[date] = mapped_column(Date)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    title: Mapped[str] = mapped_column(Text)
    # The one line after a quiet day (R44); null when `fields` say what happened.
    body: Mapped[str | None] = mapped_column(Text)
    # [[label, value], ...]: Watched devices, Outages, New devices, Waiting for review, Monitor.
    fields: Mapped[list[Any]] = mapped_column(JSONB)
    # What chat in Outpost shows.
    text: Mapped[str] = mapped_column(Text)
    # New devices waiting for review when it was written: the Review button (R45).
    waiting: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Why it was not posted.
    note: Mapped[str | None] = mapped_column(Text)
    chat_message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "chat_messages.id",
            ondelete="SET NULL",
            name="network_daily_summaries_chat_message_id_fkey",
        ),
        index=True,
    )
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey(
            "network_activity.id",
            ondelete="SET NULL",
            name="network_daily_summaries_activity_id_fkey",
        ),
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
