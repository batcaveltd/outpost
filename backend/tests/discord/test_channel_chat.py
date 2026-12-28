"""AC1: a message from the linked account in the channel is answered in the channel through
`ask`, the reply names its records, and both messages are stored in the one history as from
Discord (R32, R34, R35, R38)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.chat.models import ChatMessage
from app.discord import unreachable
from app.discord.channel_chat import answer
from app.discord.interactions import dispatcher
from app.discord.models import DiscordMessage
from tests.chat.conftest import ScriptedModel, add_check, add_device, call, say
from tests.network.conftest import configure

from .conftest import WEB_URL, connect_in_db, deliver, said


def history(db) -> list[ChatMessage]:
    db.flush()
    return list(db.scalars(select(ChatMessage).order_by(ChatMessage.at)))


def test_a_message_from_the_linked_account_is_answered_in_the_channel(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    add_device(db, "Office printer", "00:80:77:42:42:42", "192.168.1.42", state="down")
    add_check(db, now - timedelta(minutes=1), 12)
    model = ScriptedModel(
        call("list_devices", which="down"), say("Office printer is down. Nothing else is.")
    )

    answer(db, model.model, said("what is down?"), now)
    [body] = deliver(db, discord_api, now)

    # No mention was needed, and the question went to the model as chat would send it.
    assert model.requests[0]["messages"][-1]["content"].endswith("what is down?")
    assert body["content"] == "Office printer is down. Nothing else is."
    assert body["message_reference"]["message_id"] == "880000000000000001"
    assert body["allowed_mentions"] == {"parse": []}
    question, reply = history(db)
    assert (question.author, question.text, question.origin) == (
        "chris",
        "what is down?",
        "discord",
    )
    assert (reply.author, reply.origin) == ("outpost", "discord")
    assert reply.text == body["content"]


def test_the_reply_names_the_records_it_came_from(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    add_device(db, "Office printer", "00:80:77:42:42:42", "192.168.1.42", state="down")
    add_check(db, now - timedelta(minutes=1), 12)
    model = ScriptedModel(call("list_devices", which="down"), say("Office printer is down."))

    answer(db, model.model, said("what is down?"), now)
    [body] = deliver(db, discord_api, now)

    [reply] = [m for m in history(db) if m.author == "outpost"]
    assert reply.sources
    [embed] = body["embeds"]
    description = embed["description"]
    assert description.startswith("From: ")
    for source in reply.sources:
        assert f"[{source['label']}]({WEB_URL}{source['link']})" in description
    open_in_outpost = body["components"][0]["components"][-1]
    assert open_in_outpost["label"] == "Open in Outpost"
    assert open_in_outpost["url"] == f"{WEB_URL}{reply.sources[0]['link']}"


def test_channel_questions_appear_in_chat_in_outpost_marked_from_discord(
    db, discord_api, signed_in
):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    add_device(db, "Office printer", "00:80:77:42:42:42", "192.168.1.42", state="down")
    add_check(db, now - timedelta(minutes=1), 12)
    model = ScriptedModel(call("list_devices", which="down"), say("Office printer is down."))
    answer(db, model.model, said("what is down?"), now)
    db.commit()

    response = signed_in.get("/api/v1/chat/messages")

    assert response.status_code == 200, response.text
    question, reply = response.json()["messages"][-2:]
    assert (question["text"], question["origin"]) == ("what is down?", "discord")
    assert (reply["author"], reply["origin"]) == ("outpost", "discord")


def test_the_answer_is_posted_with_discord_alerts_switched_off(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    configure(db, discord_alerts=False)
    model = ScriptedModel(say("Hello."))

    answer(db, model.model, said("hello"), now)
    [body] = deliver(db, discord_api, now)

    assert body["content"].startswith("I cannot answer that.")


def test_an_answer_waits_while_discord_cannot_be_reached_and_is_not_held(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    unreachable.start(db, now)

    row = answer(db, ScriptedModel(say("Hello.")).model, said("hello"), now)
    unreachable.start(db, now)

    assert row is not None and row.status == "pending"


def test_the_discord_service_answers_messages_from_the_gateway(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    model = ScriptedModel(say("Hello."))
    db.flush()
    sessions = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
    dispatch = dispatcher(sessions, discord_api.client, lambda: now, model=lambda: model.model)

    dispatch("MESSAGE_CREATE", said("hello"))

    db.expire_all()
    [row] = db.scalars(select(DiscordMessage)).all()
    assert (row.kind, row.status, row.in_reply_to) == ("chat_reply", "pending", said("x")["id"])
    assert [m.origin for m in history(db)] == ["discord", "discord"]
