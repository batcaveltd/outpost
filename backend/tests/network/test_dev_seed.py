from datetime import UTC, datetime

from sqlalchemy import func, select

from app.chat.models import ChatMessage
from app.dev_seed import DEV_RANGE, MOCK_DEVICES, seed
from app.network.models import Activity, Alert, Device
from app.network.settings import read_settings

from .conftest import device_for


def test_the_dev_seed_confirms_the_range_and_adds_the_mock_devices_once(db):
    now = datetime(2026, 12, 23, tzinfo=UTC)

    assert seed(db, now) is True
    assert seed(db, now) is False

    assert read_settings(db).values.network_range == DEV_RANGE
    assert db.scalar(select(func.count()).select_from(Device)) == len(MOCK_DEVICES)
    printer = device_for(db, "00:80:77:42:42:42")
    assert (printer.name, printer.watched, printer.state) == ("Office printer", True, "down")


def test_the_dev_seed_adds_activity_with_a_sent_down_alert_and_a_web_change_once(db):
    now = datetime(2026, 12, 23, tzinfo=UTC)
    seed(db, now)
    seed(db, now)

    printer = device_for(db, "00:80:77:42:42:42")
    [down] = db.scalars(
        select(Activity).where(Activity.device_id == printer.id, Activity.kind == "state_changed")
    ).all()
    assert down.detail.startswith("Stopped answering. Counted as down at ")
    alert = db.scalars(select(Alert).where(Alert.activity_id == down.id)).one()
    assert alert.sent_at is not None
    sources = db.scalars(select(Activity.source).where(Activity.source == "web")).all()
    assert sources == ["web"]
    # The alert, the restart summary and the daily summary; the question and answer from
    # Discord are seeded too.
    kinds = db.scalars(
        select(ChatMessage.kind).where(ChatMessage.origin == "web").order_by(ChatMessage.kind)
    ).all()
    assert kinds == ["alert", "daily_summary", "summary"]


def test_the_dev_seed_connects_the_fake_discord_once(db):
    from app.discord.client import FakeDiscordClient
    from app.discord.connection import read_state

    now = datetime(2026, 12, 23, tzinfo=UTC)
    seed(db, now)
    assert seed(db, now) is False

    state = read_state(db)
    assert state.status == "connected"
    assert state.server is not None and state.server.name == FakeDiscordClient.SERVER.name
    assert state.channel is not None and state.channel.name == "network"
    assert state.account is not None and state.account.name == "chris"


def test_the_dev_seed_shows_the_printers_alert_as_posted_to_discord(db):
    from app.network.activity import list_activity

    seed(db, datetime(2026, 12, 23, tzinfo=UTC))

    [outcome] = [
        e.alert.discord
        for e in list_activity(db).entries
        if e.alert is not None and e.alert.discord is not None
    ]
    assert (outcome.status, outcome.mentioned) == ("posted", True)


def test_the_dev_seed_mutes_the_printer_from_its_discord_button_once(db):
    now = datetime(2026, 12, 23, tzinfo=UTC)
    seed(db, now)
    assert seed(db, now) is False

    [change] = db.scalars(select(Activity).where(Activity.source == "discord")).all()
    alert = db.get_one(Alert, change.alert_id)
    assert (change.kind, alert.kind) == ("device_muted", "down")


def test_the_dev_seed_adds_a_question_and_answer_from_discord_once(db):
    from app.chat.models import ChatMessage
    from app.discord.models import DiscordMessage

    now = datetime(2026, 12, 23, tzinfo=UTC)
    seed(db, now)
    assert seed(db, now) is False

    asked = db.scalars(
        select(ChatMessage).where(ChatMessage.origin == "discord").order_by(ChatMessage.at)
    ).all()
    assert [(m.author, m.kind) for m in asked] == [("chris", "question"), ("outpost", "answer")]
    [row] = db.scalars(select(DiscordMessage).where(DiscordMessage.kind == "chat_reply")).all()
    assert (row.chat_message_id, row.status) == (asked[1].id, "posted")


def test_the_dev_seed_posts_the_latest_daily_summary_once(db):
    from app.discord.models import DailySummary

    # Midnight UTC is before 8:00 AM, so the latest summary due was yesterday's.
    now = datetime(2026, 12, 23, tzinfo=UTC)
    seed(db, now)
    assert seed(db, now) is False

    [summary] = db.scalars(select(DailySummary)).all()
    assert (summary.day.isoformat(), summary.status) == ("2026-12-21", "posted")
    assert summary.due_at == datetime(2026, 12, 22, 8, 0, tzinfo=UTC)
    assert summary.chat_message_id is not None and summary.activity_id is not None


def test_the_dev_seed_leaves_discord_alone_with_the_real_client(db):
    from app.discord.connection import read_state

    seed(db, datetime(2026, 12, 23, tzinfo=UTC), discord=False)
    assert read_state(db).status == "not_connected"
