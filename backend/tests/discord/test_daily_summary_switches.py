"""AC2: while the daily summary is off or Discord is not connected the monitor writes no chat
message, outbox row, Activity entry or summary row (R46, PLAN-0002 Q6), and the summary has a
Review button only while New devices wait (R45)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.chat.models import ChatMessage
from app.discord.daily_summary import write_due_summary
from app.discord.models import DailySummary, DiscordConnection, DiscordMessage
from app.network.models import Activity, Device
from tests.network.conftest import Channel, check, configure, host

from .conftest import WEB_URL, connect_in_db, deliver, embed, link

TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
DUE = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)


def nothing_written(db) -> None:
    db.flush()
    assert db.scalar(select(func.count()).select_from(DailySummary)) == 0
    assert (
        db.scalar(
            select(func.count()).select_from(ChatMessage).where(ChatMessage.kind == "daily_summary")
        )
        == 0
    )
    assert (
        db.scalar(
            select(func.count())
            .select_from(DiscordMessage)
            .where(DiscordMessage.kind == "daily_summary")
        )
        == 0
    )
    assert (
        db.scalar(
            select(func.count()).select_from(Activity).where(Activity.kind == "daily_summary")
        )
        == 0
    )


def no_one_waits(db) -> None:
    for device in db.scalars(select(Device)):
        device.review_state = "kept"
    db.flush()


def summary_body(db, api) -> dict[str, object]:
    [body] = [
        b
        for b in deliver(db, api, DUE + timedelta(seconds=2))
        if embed(b)["title"].startswith("Yesterday")
    ]
    return body


def buttons(body: dict[str, object]) -> list[tuple[str, str]]:
    [row] = body["components"]
    return [(b["label"], b["url"]) for b in row["components"]]


def test_nothing_is_written_while_the_summary_is_off(db, discord_on):
    configure(db, daily_summary_enabled=False)

    assert write_due_summary(db, DUE) is None

    nothing_written(db)


def test_nothing_is_written_while_discord_is_not_connected(db, channel):
    assert write_due_summary(db, DUE) is None

    nothing_written(db)


def test_nothing_is_written_while_discord_is_only_partly_connected(db, discord_on):
    connection = db.scalars(select(DiscordConnection)).one()
    connection.account_id = connection.account_name = connection.connected_at = None
    db.flush()

    assert write_due_summary(db, DUE) is None

    nothing_written(db)


def test_a_summary_after_turning_it_back_on_covers_the_day_before(db, discord_on):
    configure(db, daily_summary_enabled=False)
    write_due_summary(db, DUE)
    configure(db, daily_summary_enabled=True)

    summary = write_due_summary(db, DUE + timedelta(hours=1))

    assert summary is not None and summary.day.isoformat() == "2026-12-01"


def test_the_review_button_shows_while_new_devices_wait(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE, PLUG_HERE)
    no_one_waits(db)
    check(db, discord_on, 60, TV_HERE, PLUG_HERE, host("10:00:00:00:00:01", "192.168.1.90"))

    write_due_summary(db, DUE)
    body = summary_body(db, discord_api)

    assert buttons(body)[0] == ("Review 1 device", f"{WEB_URL}/review")
    assert link(body) == f"{WEB_URL}/"


def test_no_review_button_when_no_new_device_waits(db, discord_on, discord_api):
    check(db, discord_on, 0, TV_HERE)
    no_one_waits(db)

    write_due_summary(db, DUE)
    body = summary_body(db, discord_api)

    assert [label for label, _ in buttons(body)] == ["Open in Outpost"]


def test_chat_carries_the_review_count_of_the_summary(db, signed_in, discord_api):
    configure(db, network_range="192.168.1.0/24")
    connect_in_db(db, discord_api, DUE - timedelta(days=3))
    check(db, Channel(), 0, TV_HERE, PLUG_HERE)

    write_due_summary(db, DUE)
    response = signed_in.get("/api/v1/chat/messages")

    assert response.status_code == 200
    [summary] = [m for m in response.json()["messages"] if m["kind"] == "daily_summary"]
    # The router and both devices first seen at T0 wait for review.
    assert summary["summary"] == {"title": "Yesterday, Tuesday December 1", "waiting": 3}
    assert summary["text"].startswith("Yesterday, Tuesday December 1.")


def test_the_summary_is_posted_with_discord_alerts_switched_off(db, discord_on, discord_api):
    configure(db, discord_alerts=False)

    write_due_summary(db, DUE)
    body = summary_body(db, discord_api)

    assert embed(body)["title"].startswith("Yesterday, Tuesday December 1")
