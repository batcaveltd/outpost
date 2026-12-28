"""AC3: a summary due while Discord cannot be reached appears in chat in Outpost on time, is
posted once after the catch-up message, marked with the time it was due, and recorded as
posted late; or, if Discord is still unreachable when the next one is due, it is recorded
as not posted (R58)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.chat.models import ChatMessage
from app.discord.daily_summary import SKIPPED, write_due_summary
from app.discord.models import DailySummary
from app.network.activity import list_activity
from tests.network.conftest import at, check, host

from .conftest import embed, note, outbox, service

TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
DUE = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)
NEXT_DUE = DUE + timedelta(days=1)


def unreachable_with_a_held_alert(db, channel, api) -> None:
    """Discord stops answering at 12:01 PM on December 1, when the plug's alert is posted."""
    check(db, channel, 0, TV_HERE)
    api.reachable = False
    check(db, channel, 60, TV_HERE, PLUG_HERE)
    service(db, api, at(61))


def summary_outcome(db, summary: DailySummary):
    [entry] = [e for e in list_activity(db, "discord").entries if e.id == summary.activity_id]
    assert entry.daily_summary is not None
    return entry.daily_summary


def test_a_summary_due_while_discord_is_unreachable_is_in_chat_on_time(db, discord_on, discord_api):
    unreachable_with_a_held_alert(db, discord_on, discord_api)

    summary = write_due_summary(db, DUE)
    service(db, discord_api, DUE + timedelta(seconds=2))

    assert summary is not None
    message = db.get_one(ChatMessage, summary.chat_message_id)
    assert message.at == DUE
    *_, row = outbox(db)
    assert (row.kind, row.status) == ("daily_summary", "held")
    assert summary_outcome(db, summary).status == "held"


def test_a_held_summary_is_posted_once_after_the_catch_up_marked_late(db, discord_on, discord_api):
    unreachable_with_a_held_alert(db, discord_on, discord_api)
    summary = write_due_summary(db, DUE)
    assert summary is not None
    discord_api.reachable = True

    catch_up, posted = service(db, discord_api, DUE + timedelta(hours=1))
    again = service(db, discord_api, DUE + timedelta(hours=1, seconds=2))

    assert embed(catch_up)["title"].startswith("Outpost could not reach Discord")
    assert embed(posted)["title"] == summary.title
    assert note(posted) == "Due at 8:00 AM. Posted late: Outpost could not reach Discord then."
    assert again == []
    db.refresh(summary)
    assert (summary.status, summary.posted_at) == ("posted_late", DUE + timedelta(hours=1))
    outcome = summary_outcome(db, summary)
    assert (outcome.status, outcome.due_at) == ("posted_late", DUE)


def test_a_summary_still_held_when_the_next_is_due_is_recorded_as_not_posted(
    db, discord_on, discord_api
):
    unreachable_with_a_held_alert(db, discord_on, discord_api)
    first = write_due_summary(db, DUE)
    service(db, discord_api, DUE + timedelta(seconds=2))

    second = write_due_summary(db, NEXT_DUE)

    assert first is not None and second is not None
    db.refresh(first)
    assert (first.status, first.note) == ("skipped", SKIPPED)
    outcome = summary_outcome(db, first)
    assert (outcome.status, outcome.note) == ("not_posted", SKIPPED)


def test_only_the_newer_summary_is_posted_when_discord_comes_back(db, discord_on, discord_api):
    unreachable_with_a_held_alert(db, discord_on, discord_api)
    write_due_summary(db, DUE)
    service(db, discord_api, DUE + timedelta(seconds=2))
    second = write_due_summary(db, NEXT_DUE)
    assert second is not None
    discord_api.reachable = True

    posted = service(db, discord_api, NEXT_DUE + timedelta(minutes=5))

    titles = [embed(body)["title"] for body in posted]
    assert titles[1:] == ["Yesterday, Wednesday December 2: all quiet."]
    assert titles[0].startswith("Outpost could not reach Discord")
    statuses = {
        s.day.isoformat(): s.status
        for s in db.scalars(select(DailySummary).order_by(DailySummary.day))
    }
    assert statuses == {"2026-12-01": "skipped", "2026-12-02": "posted_late"}


def test_a_summary_posted_on_time_is_not_marked_late(db, discord_on, discord_api):
    summary = write_due_summary(db, DUE)
    [posted] = service(db, discord_api, DUE + timedelta(seconds=2))

    assert note(posted) == ""
    assert summary is not None
    db.refresh(summary)
    assert summary.status == "posted"
    assert summary_outcome(db, summary).status == "posted"
