"""AC2: Send test stores a test alert in chat and posts it to the notification channel (R55).
PLAN-0002 B, AC6: it also posts to the Discord channel and reports each destination (R18)."""

import httpx
import pytest
from sqlalchemy import select

from app.chat.models import ChatMessage
from app.discord.models import DiscordMessage
from app.network.alerts import CHANNEL_UNSET, TEST_TEXT
from app.network.models import Alert
from tests.discord.conftest import CHRIS, NETWORK, DiscordApi, connect_in_db

from .conftest import T0, TOPIC, Channel, configure

URL = "/api/v1/network/alerts/test"


@pytest.fixture
def stub_channel(signed_in):
    """Route the API's notifier to a stub channel; returns the stub."""
    from app.main import app
    from app.network.routes import get_notifier

    channel = Channel()
    app.dependency_overrides[get_notifier] = lambda: channel.notifier
    yield channel
    app.dependency_overrides.pop(get_notifier, None)


def test_send_test_stores_a_test_alert_in_chat_and_posts_it(db, signed_in, stub_channel):
    configure(db, ntfy_topic_url=TOPIC)

    response = signed_in.post(URL)

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["kind"] == "test"
    assert body["text"] == TEST_TEXT
    assert body["sent_at"] is not None
    assert body["channel_posted_at"] is not None
    assert body["channel_note"] is None
    assert stub_channel.posts == [(TOPIC, "Test alert", TEST_TEXT)]
    alert = db.scalars(select(Alert).where(Alert.kind == "test")).one()
    assert alert.activity_id is None
    message = db.scalars(select(ChatMessage).where(ChatMessage.alert_id == alert.id)).one()
    assert (message.kind, message.author, message.text) == ("alert", "outpost", TEST_TEXT)


def test_the_test_alert_shows_in_the_chat_history(db, signed_in, stub_channel):
    configure(db, ntfy_topic_url=TOPIC)
    signed_in.post(URL)

    messages = signed_in.get("/api/v1/chat/messages").json()["messages"]

    [message] = [m for m in messages if m["kind"] == "alert"]
    assert message["text"] == TEST_TEXT
    assert message["alert"]["kind"] == "test"
    assert message["alert"]["device_id"] is None


def test_send_test_posts_even_during_quiet_hours(db, signed_in, stub_channel):
    configure(db, ntfy_topic_url=TOPIC, quiet_hours={"start": "00:00", "end": "23:59"})

    response = signed_in.post(URL)

    assert response.status_code == 201
    assert response.json()["channel_posted_at"] is not None
    assert len(stub_channel.posts) == 1


def test_without_a_channel_the_test_alert_goes_to_chat_and_says_why_it_was_not_posted(
    db, signed_in, stub_channel
):
    response = signed_in.post(URL)

    assert response.status_code == 201
    assert response.json()["channel_note"] == CHANNEL_UNSET
    assert stub_channel.posts == []
    assert db.scalars(select(ChatMessage).where(ChatMessage.kind == "alert")).one()


def test_a_channel_that_fails_is_reported_on_the_test_alert(db, signed_in, stub_channel):
    configure(db, ntfy_topic_url=TOPIC)
    stub_channel.status = 503

    response = signed_in.post(URL)

    assert response.status_code == 201
    assert response.json()["channel_posted_at"] is None
    assert response.json()["channel_note"] == ("Not posted: The notification channel answered 503.")


def test_send_test_needs_a_session(client):
    assert client.post(URL).status_code == 401


def test_send_test_answers_only_post(signed_in, stub_channel):
    assert signed_in.get(URL).status_code == 405
    assert stub_channel.posts == []


# --- Discord (R18): Send test posts to the channel and reports each destination ------------


@pytest.fixture
def discord_api(signed_in):
    """Discord's API stubbed at the HTTP boundary, used by the Send test route."""
    from app.discord.routes import get_discord_client
    from app.main import app

    api = DiscordApi()
    app.dependency_overrides[get_discord_client] = lambda: api.client
    yield api
    app.dependency_overrides.pop(get_discord_client, None)


@pytest.fixture
def connected(db, discord_api):
    connect_in_db(db, discord_api, T0)
    return discord_api


def results(response) -> dict[str, tuple[str, str]]:
    body = response.json()["results"]
    return {name: (r["outcome"], r["text"]) for name, r in body.items()}


def test_send_test_posts_to_the_discord_channel_and_reports_each_destination(
    db, signed_in, stub_channel, connected
):
    response = signed_in.post(URL)

    assert response.status_code == 201, response.text
    assert results(response) == {
        "chat": ("sent", "sent"),
        "discord": ("sent", "posted to # network"),
        "ntfy": ("off", "no topic URL set"),
    }
    [(channel_id, body)] = connected.posted
    assert channel_id == NETWORK
    assert body["embeds"][0]["title"] == "Test message from Outpost."
    assert body["content"] == "<@" + str(CHRIS["id"]) + ">"
    row = db.scalars(select(DiscordMessage)).one()
    assert (row.kind, row.status) == ("test", "posted")


def test_send_test_reports_ntfy_and_discord_both_sent(db, signed_in, stub_channel, connected):
    configure(db, ntfy_topic_url=TOPIC)

    response = signed_in.post(URL)

    assert results(response) == {
        "chat": ("sent", "sent"),
        "discord": ("sent", "posted to # network"),
        "ntfy": ("sent", "sent"),
    }
    assert len(stub_channel.posts) == 1


def test_send_test_posts_to_discord_even_during_quiet_hours(db, signed_in, stub_channel, connected):
    configure(db, quiet_hours={"start": "00:00", "end": "23:59"})

    response = signed_in.post(URL)

    assert results(response)["discord"] == ("sent", "posted to # network")
    assert "flags" not in connected.posted[0][1]


def test_send_test_says_discord_is_not_connected(db, signed_in, stub_channel, discord_api):
    response = signed_in.post(URL)

    assert results(response)["discord"] == ("off", "not connected")
    assert discord_api.posted == []
    assert db.scalars(select(DiscordMessage)).all() == []


def test_send_test_says_discord_is_off(db, signed_in, stub_channel, connected):
    configure(db, discord_alerts=False, phone_notifications=False)

    response = signed_in.post(URL)

    assert results(response) == {
        "chat": ("sent", "sent"),
        "discord": ("off", "off"),
        "ntfy": ("off", "off"),
    }
    assert connected.posted == []


def test_send_test_reports_why_discord_did_not_take_it(db, signed_in, stub_channel, connected):
    connected.post_answers.append(httpx.Response(403, json={"message": "Missing Access"}))

    response = signed_in.post(URL)

    assert response.status_code == 201
    assert results(response)["discord"] == ("failed", "not posted: Discord answered 403")
    row = db.scalars(select(DiscordMessage)).one()
    assert (row.status, row.note) == ("failed", "Not posted: Discord answered 403.")


def test_send_test_reports_discord_unreachable_and_does_not_queue_it(
    db, signed_in, stub_channel, connected
):
    connected.reachable = False

    response = signed_in.post(URL)

    assert results(response)["discord"] == ("failed", "not posted: Discord could not be reached")
    assert db.scalars(select(DiscordMessage)).one().status == "failed"


def test_send_test_reports_a_failed_ntfy_post(db, signed_in, stub_channel, discord_api):
    configure(db, ntfy_topic_url=TOPIC)
    stub_channel.status = 503

    response = signed_in.post(URL)

    assert results(response)["ntfy"] == (
        "failed",
        "not posted: The notification channel answered 503",
    )
