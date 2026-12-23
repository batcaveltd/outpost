"""Chat messages, shared by every module. Migration `0006` creates the table.

Alerts (R42) and the restart summary (R21) are written by the Network module; work order E
adds Chris's questions and the answers, with their sources and changes.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

AUTHORS = ("outpost", "chris")
MESSAGE_KINDS = ("alert", "summary")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("author IN ('outpost', 'chris')", name="chat_messages_author"),
        CheckConstraint("kind IN ('alert', 'summary')", name="chat_messages_kind"),
        UniqueConstraint("alert_id", name="chat_messages_alert_id_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    author: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    sources: Mapped[list[Any] | None] = mapped_column(JSONB)
    changes: Mapped[list[Any] | None] = mapped_column(JSONB)
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("network_alerts.id", ondelete="SET NULL")
    )
    # The Activity entry a summary is about, such as the No data period of a restart.
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("network_activity.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
