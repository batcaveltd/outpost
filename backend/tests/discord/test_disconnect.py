"""Disconnecting deletes the secret and the connection (R6)."""

from sqlalchemy import func, select

from app.discord.models import DiscordConnection

from .conftest import connect

URL = "/api/v1/network/discord"


def test_disconnecting_deletes_the_secret_and_the_connection(discord, discord_api, db):
    connect(discord, discord_api)

    response = discord.delete(URL)

    assert response.status_code == 204
    assert db.scalar(select(func.count()).select_from(DiscordConnection)) == 0
    state = discord.get(URL).json()
    assert state == {
        "status": "not_connected",
        "secret_saved_at": None,
        "server": None,
        "channel": None,
        "account": None,
        "link_code": None,
        "web_url": None,
        "connected_at": None,
        "last_delivered_at": None,
        "unreachable_since": None,
    }


def test_after_disconnecting_the_next_steps_need_a_new_secret(discord, discord_api):
    connect(discord, discord_api)
    discord.delete(URL)
    assert discord.post(f"{URL}/link").status_code == 409


def test_disconnecting_when_not_connected_answers_204(discord):
    assert discord.delete(URL).status_code == 204
