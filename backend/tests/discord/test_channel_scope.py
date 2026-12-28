"""AC2: a message from another account, from a bot, in another channel or in a direct message
gets no reply and stores nothing (R4, R33)."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.chat.models import ChatMessage
from app.discord.channel_chat import answer
from app.discord.models import DiscordConnection, DiscordMessage
from tests.chat.conftest import ScriptedModel, say

from .conftest import BOT, CABIN, DIRECT, GENERAL, SAM, connect_in_db, said


def stored(db) -> tuple[int, int]:
    db.flush()
    return (
        db.scalar(select(func.count()).select_from(ChatMessage)) or 0,
        db.scalar(select(func.count()).select_from(DiscordMessage)) or 0,
    )


@pytest.mark.parametrize(
    "message",
    [
        pytest.param(said("is the wifi down?", user=SAM), id="another account"),
        pytest.param(said("is the wifi down?", user=BOT), id="a bot"),
        pytest.param(said("is the wifi down?", channel_id=GENERAL), id="another channel"),
        pytest.param(said("is the wifi down?", guild_id=CABIN), id="another server"),
        pytest.param(
            said("is the wifi down?", channel_id=DIRECT, guild_id=None), id="a direct message"
        ),
    ],
)
def test_a_message_outpost_must_not_answer_gets_no_reply_and_stores_nothing(
    db, discord_api, message
):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    model = ScriptedModel(say("It is up."))

    queued = answer(db, model.model, message, now)

    assert queued is None
    assert stored(db) == (0, 0)
    assert model.requests == []


def test_a_bot_message_carrying_the_linked_accounts_id_is_not_answered(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    model = ScriptedModel(say("It is up."))
    impostor = {**BOT, "id": "411"}

    assert answer(db, model.model, said("is the wifi down?", user=impostor), now) is None
    assert stored(db) == (0, 0)


def test_the_link_code_posted_again_is_not_a_question(db, discord_api):
    now = datetime.now(UTC)
    connection = connect_in_db(db, discord_api, now)
    connection.link_code = "OP-4821"
    model = ScriptedModel(say("It is up."))

    assert answer(db, model.model, said("OP-4821"), now) is None
    assert stored(db) == (0, 0)


def test_nothing_is_answered_while_discord_is_not_connected(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    db.query(DiscordConnection).delete()
    model = ScriptedModel(say("It is up."))

    assert answer(db, model.model, said("is the wifi down?"), now) is None
    assert stored(db) == (0, 0)
    assert model.requests == []
