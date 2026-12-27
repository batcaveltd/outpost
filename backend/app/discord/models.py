"""The Discord module's records. Migration `0009` creates `network_discord_connection`; the
invariants below are mirrored there."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, String, Text, UniqueConstraint, func, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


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
