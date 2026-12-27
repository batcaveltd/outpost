"""Chat messages, shared by every module. Migrations `0006` and `0007` create the table;
`0013` adds `origin`.

Alerts (R42), the restart summary (R21) and the first-scan message (R2) are written by the
Network module; `app.chat.service` writes Chris's questions and the answers, with the records
they came from (`sources`), the changes they made (`changes`) and the devices a request
matched (`matches`).
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base

AUTHORS = ("outpost", "chris")
# `daily_summary`: the summary of the day before (PRD-0002 R45), migration 0014.
MESSAGE_KINDS = ("alert", "summary", "first_scan", "question", "answer", "daily_summary")
# Where a question or answer was asked: chat in Outpost, or the Discord channel (PRD-0002 R38).
ORIGINS = ("web", "discord")


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("author IN ('outpost', 'chris')", name="chat_messages_author"),
        CheckConstraint(
            "kind IN ('alert', 'summary', 'first_scan', 'question', 'answer', 'daily_summary')",
            name="chat_messages_kind",
        ),
        CheckConstraint("origin IN ('web', 'discord')", name="chat_messages_origin"),
        UniqueConstraint("alert_id", name="chat_messages_alert_id_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    author: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(String(16), default="web", server_default="web")
    sources: Mapped[list[Any] | None] = mapped_column(JSONB)
    changes: Mapped[list[Any] | None] = mapped_column(JSONB)
    matches: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("network_alerts.id", ondelete="SET NULL")
    )
    # The Activity entry a summary is about, such as the No data period of a restart.
    activity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("network_activity.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
