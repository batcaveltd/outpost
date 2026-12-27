"""Retention deletes Discord's history by age: messages, daily summaries and unreachable
periods that ended before the cutoff (R61, PLAN-0002 data model)."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.discord.models import DailySummary, DiscordMessage, DiscordUnreachablePeriod
from app.network.retention import delete_old_history

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
OLD = NOW - timedelta(days=400)
RECENT = NOW - timedelta(days=3)


def summary(day: date, due_at: datetime) -> DailySummary:
    return DailySummary(
        day=day,
        due_at=due_at,
        title="Yesterday",
        body="All quiet.",
        fields=[],
        text="Yesterday: all quiet.",
        waiting=0,
        status="skipped",
    )


def test_old_discord_history_is_deleted_and_recent_history_kept(db):
    old_summary, recent_summary = summary(OLD.date(), OLD), summary(RECENT.date(), RECENT)
    db.add_all(
        [
            old_summary,
            recent_summary,
            DiscordUnreachablePeriod(started_at=OLD, ended_at=OLD + timedelta(hours=1)),
            DiscordUnreachablePeriod(started_at=RECENT, ended_at=RECENT + timedelta(hours=1)),
            # Still open: kept until it ends.
            DiscordUnreachablePeriod(started_at=OLD, ended_at=None),
            DiscordMessage(kind="catch_up", status="posted", queued_at=OLD, posted_at=OLD),
            DiscordMessage(kind="catch_up", status="posted", queued_at=RECENT, posted_at=RECENT),
        ]
    )
    db.flush()

    result = delete_old_history(db, NOW)

    assert (result.daily_summaries, result.unreachable_periods) == (1, 1)
    assert result.discord_messages == 1
    assert [s.day for s in db.scalars(select(DailySummary))] == [RECENT.date()]
    assert [m.queued_at for m in db.scalars(select(DiscordMessage))] == [RECENT]
    assert sorted(
        (p.started_at, p.ended_at is None) for p in db.scalars(select(DiscordUnreachablePeriod))
    ) == [(OLD, True), (RECENT, False)]
