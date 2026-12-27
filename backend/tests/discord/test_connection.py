"""Connecting Discord from Settings (R1, R2): secret, server and channel, linked account."""

from datetime import datetime

import pytest

from .conftest import (
    ALERTS,
    CABIN,
    CHRIS,
    GENERAL,
    HOME,
    NETWORK,
    OTHER_SECRET,
    SAM,
    SECRET,
    WEB_URL,
    DiscordApi,
    choose,
    connect,
)

URL = "/api/v1/network/discord"


def save(client, secret: str = SECRET):
    return client.put(f"{URL}/secret", json={"secret": secret})


def test_connecting_and_linking_stores_the_connection_and_reads_back_every_field(
    discord, discord_api: DiscordApi
):
    saved = save(discord)
    assert saved.status_code == 200
    assert saved.json()["servers"] == [
        {"id": HOME, "name": "Home"},
        {"id": CABIN, "name": "Cabin"},
    ]
    assert saved.json()["state"]["status"] == "not_connected"

    channels = discord.get(f"{URL}/servers/{HOME}/channels")
    assert channels.status_code == 200
    # Text channels only, in Discord's order.
    assert channels.json()["channels"] == [
        {"id": GENERAL, "name": "general"},
        {"id": NETWORK, "name": "network"},
    ]

    chosen = choose(discord)
    assert chosen["status"] == "not_connected"
    assert chosen["channel"] == {"id": NETWORK, "name": "network"}
    code = chosen["link_code"]
    assert isinstance(code, str) and len(code) == 7

    discord_api.post(NETWORK, f"Linking Outpost: {code}", CHRIS)
    linked = discord.post(f"{URL}/link")
    assert linked.status_code == 200

    state = discord.get(URL).json()
    assert state["status"] == "connected"
    assert state["server"] == {"id": HOME, "name": "Home"}
    assert state["channel"] == {"id": NETWORK, "name": "network"}
    assert state["account"] == {"id": CHRIS["id"], "name": "Chris"}
    assert state["web_url"] == WEB_URL
    assert state["link_code"] is None
    assert state["last_delivered_at"] is None
    assert datetime.fromisoformat(state["connected_at"])
    assert datetime.fromisoformat(state["secret_saved_at"])


def test_before_anything_is_saved_the_state_is_not_connected(discord):
    state = discord.get(URL).json()
    assert state["status"] == "not_connected"
    assert state["secret_saved_at"] is None
    assert state["server"] is None


def test_a_secret_discord_rejects_answers_422_and_stores_nothing(discord, discord_api):
    response = save(discord, OTHER_SECRET)
    assert response.status_code == 422
    assert response.json() == {"detail": "Discord did not accept this secret"}
    assert discord.get(URL).json()["secret_saved_at"] is None


@pytest.mark.parametrize("secret", ["", "   ", "two words", "x" * 201])
def test_a_secret_that_cannot_be_a_token_answers_422(discord, discord_api, secret):
    response = save(discord, secret)
    assert response.status_code == 422
    assert discord_api.requests == []


def test_saving_a_secret_while_discord_does_not_answer_answers_502(discord, discord_api):
    discord_api.reachable = False
    response = save(discord)
    assert response.status_code == 502
    assert discord.get(URL).json()["secret_saved_at"] is None


def test_channels_need_a_saved_secret(discord):
    assert discord.get(f"{URL}/servers/{HOME}/channels").status_code == 409


def test_channels_of_a_server_the_bot_is_not_in_answer_404(discord):
    save(discord)
    assert discord.get(f"{URL}/servers/999/channels").status_code == 404


def test_choosing_a_channel_needs_a_saved_secret(discord):
    response = discord.put(
        f"{URL}/connection",
        json={"server_id": HOME, "channel_id": NETWORK, "web_url": WEB_URL},
    )
    assert response.status_code == 409


def test_a_channel_from_another_server_answers_422(discord):
    save(discord)
    response = discord.put(
        f"{URL}/connection",
        json={"server_id": HOME, "channel_id": ALERTS, "web_url": WEB_URL},
    )
    assert response.status_code == 422
    assert discord.get(URL).json()["channel"] is None


@pytest.mark.parametrize(
    "web_url",
    ["http://192.168.1.10/settings", "ftp://192.168.1.10", "192.168.1.10", "http://x/?a=1"],
)
def test_a_web_url_that_is_not_an_origin_answers_422(discord, web_url):
    save(discord)
    response = discord.put(
        f"{URL}/connection",
        json={"server_id": HOME, "channel_id": NETWORK, "web_url": web_url},
    )
    assert response.status_code == 422


def test_linking_answers_409_when_no_message_holds_the_code(discord, discord_api):
    save(discord)
    choose(discord)
    discord_api.post(NETWORK, "hello", CHRIS)
    response = discord.post(f"{URL}/link")
    assert response.status_code == 409
    assert "holds the code" in response.json()["detail"]
    assert discord.get(URL).json()["account"] is None


def test_linking_ignores_the_code_posted_by_a_bot(discord, discord_api):
    save(discord)
    code = choose(discord)["link_code"]
    discord_api.post(NETWORK, code, {"id": "499", "username": "outpost", "bot": True})
    assert discord.post(f"{URL}/link").status_code == 409


def test_linking_answers_409_before_a_channel_is_chosen(discord):
    save(discord)
    assert discord.post(f"{URL}/link").status_code == 409


def test_linking_answers_409_without_a_saved_secret(discord):
    assert discord.post(f"{URL}/link").status_code == 409


def test_the_channel_can_be_changed_and_keeps_the_linked_account(discord, discord_api):
    connect(discord, discord_api)
    state = choose(discord, HOME, GENERAL)
    assert state["status"] == "connected"
    assert state["channel"] == {"id": GENERAL, "name": "general"}
    assert state["account"] == {"id": CHRIS["id"], "name": "Chris"}


def test_the_linked_account_can_be_changed_with_a_new_code(discord, discord_api):
    first = connect(discord, discord_api)
    code = choose(discord)["link_code"]
    discord_api.post(NETWORK, code, SAM)
    state = discord.post(f"{URL}/link").json()
    assert state["account"] == {"id": SAM["id"], "name": "sam"}
    # Still connected since the first link.
    assert state["connected_at"] == first["connected_at"]


def test_changing_the_server_drops_the_linked_account(discord, discord_api):
    connect(discord, discord_api)
    state = choose(discord, CABIN, ALERTS)
    assert state["status"] == "not_connected"
    assert state["account"] is None
    assert state["connected_at"] is None


ROUTES = [
    ("GET", URL),
    ("PUT", f"{URL}/secret"),
    ("GET", f"{URL}/servers/{HOME}/channels"),
    ("PUT", f"{URL}/connection"),
    ("POST", f"{URL}/link"),
    ("DELETE", URL),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_every_discord_route_answers_401_without_a_session(client, method, path):
    assert client.request(method, path, json={}).status_code == 401
