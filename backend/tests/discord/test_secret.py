"""The connection secret is never shown, returned or logged, and can be replaced (R3)."""

import logging

import pytest
from sqlalchemy import select

from app.discord.models import DiscordConnection

from .conftest import CABIN, HOME, NETWORK, OTHER_SECRET, SECRET, DiscordApi, choose, connect

URL = "/api/v1/network/discord"


def every_route(client, api: DiscordApi) -> list[str]:
    """Each Discord and settings route, in success and failure, returning the bodies."""
    bodies = []

    def keep(response) -> None:
        bodies.append(response.text)

    keep(client.put(f"{URL}/secret", json={"secret": OTHER_SECRET}))  # rejected: 422
    keep(client.put(f"{URL}/secret", json={"secret": f"{SECRET} {SECRET}"}))  # not a token: 422
    keep(client.put(f"{URL}/secret", json={"secret": 7, "token": SECRET}))  # wrong shape: 422
    keep(client.put(f"{URL}/secret", json={"secret": SECRET}))
    keep(client.get(f"{URL}/servers/{HOME}/channels"))
    keep(client.get(f"{URL}/servers/999/channels"))  # 404
    state = client.put(
        f"{URL}/connection",
        json={"server_id": HOME, "channel_id": NETWORK, "web_url": "http://192.168.1.10"},
    )
    keep(state)
    keep(client.post(f"{URL}/link"))  # no message holds the code: 409
    api.post(NETWORK, state.json()["link_code"], {"id": "411", "username": "chris"})
    keep(client.post(f"{URL}/link"))
    keep(client.get(URL))
    keep(client.get("/api/v1/network/settings"))
    keep(client.get("/openapi.json"))
    api.reachable = False
    keep(client.put(f"{URL}/secret", json={"secret": SECRET}))  # 502
    keep(client.get(f"{URL}/servers/{HOME}/channels"))  # 502
    api.reachable = True
    api.token = OTHER_SECRET
    keep(client.post(f"{URL}/link"))  # the saved secret is now rejected: 409
    return bodies


def test_no_response_contains_the_secret(discord, discord_api):
    bodies = every_route(discord, discord_api)
    assert len(bodies) == 15
    for body in bodies:
        assert SECRET not in body
        assert OTHER_SECRET not in body


def test_no_log_record_contains_the_secret(discord, discord_api, caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.DEBUG):
        every_route(discord, discord_api)
    assert caplog.records, "the failures above should have been logged"
    for record in caplog.records:
        assert SECRET not in record.getMessage()
        assert OTHER_SECRET not in record.getMessage()


def test_saving_a_new_secret_replaces_the_old_one(discord, discord_api, db):
    connect(discord, discord_api)
    discord_api.token = OTHER_SECRET

    response = discord.put(f"{URL}/secret", json={"secret": OTHER_SECRET})

    assert response.status_code == 200
    [row] = db.scalars(select(DiscordConnection)).all()
    assert row.bot_token == OTHER_SECRET
    state = response.json()["state"]
    assert state["status"] == "connected"
    assert state["channel"]["name"] == "network"
    # Later calls use the new secret.
    discord_api.requests.clear()
    assert discord.get(f"{URL}/servers/{HOME}/channels").status_code == 200
    assert discord_api.requests[0].headers["Authorization"] == f"Bot {OTHER_SECRET}"


def test_a_new_secret_for_a_bot_outside_the_server_forgets_the_channel(discord, discord_api):
    connect(discord, discord_api)
    discord_api.token = OTHER_SECRET
    discord_api.guilds = [{"id": CABIN, "name": "Cabin"}]

    state = discord.put(f"{URL}/secret", json={"secret": OTHER_SECRET}).json()["state"]

    assert state["status"] == "not_connected"
    assert state["server"] is None
    assert state["channel"] is None
    assert state["account"] is None


def test_a_rejected_replacement_keeps_the_saved_secret(discord, discord_api, db):
    connect(discord, discord_api)
    assert discord.put(f"{URL}/secret", json={"secret": OTHER_SECRET}).status_code == 422
    assert db.scalars(select(DiscordConnection)).one().bot_token == SECRET
    assert choose(discord)["status"] == "connected"
