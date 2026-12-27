"""What happened to an alert in Discord, as Activity states it (R53)."""

from collections.abc import Iterable
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased

from app.discord.models import DiscordMessage

type DiscordStatus = Literal["pending", "posted", "held", "caught_up", "not_posted"]


class DiscordOutcome(BaseModel):
    status: DiscordStatus
    # When it was posted; for `caught_up`, when the catch-up that listed it was posted.
    posted_at: datetime | None
    # Posted without a notification (quiet hours, R16).
    silent: bool
    mentioned: bool
    # Posted as a reply to the outage's Down message (R20).
    reply: bool
    # When the Down message was edited because the device came back (R19).
    edited_at: datetime | None
    # Why it was not posted, or why its edit was not made.
    note: str | None


_STATUS: dict[str, DiscordStatus] = {
    "pending": "pending",
    "posted": "posted",
    "held": "held",
    "caught_up": "caught_up",
    "failed": "not_posted",
    "skipped": "not_posted",
}


def discord_outcomes(session: Session, alert_ids: Iterable[UUID]) -> dict[UUID, DiscordOutcome]:
    """Each alert's outcome, from the first message queued for it. An alert that was held
    and then got an outage message (R49) reads as caught up."""
    ids = list(alert_ids)
    if not ids:
        return {}
    summary = aliased(DiscordMessage)
    rows = session.execute(
        select(DiscordMessage, summary.posted_at)
        .outerjoin(summary, summary.id == DiscordMessage.summary_id)
        .where(DiscordMessage.alert_id.in_(ids), DiscordMessage.kind == "alert")
        .order_by(DiscordMessage.id)
    ).all()
    outcomes: dict[UUID, DiscordOutcome] = {}
    for row, summary_posted_at in rows:
        if row.alert_id is None or row.alert_id in outcomes:
            continue
        status = _STATUS[row.status]
        outcomes[row.alert_id] = DiscordOutcome(
            status=status,
            posted_at=row.posted_at if status == "posted" else summary_posted_at,
            silent=row.silent,
            mentioned=row.mentioned,
            reply=row.reply_to_id is not None,
            edited_at=row.edited_at,
            note=row.note,
        )
    return outcomes
