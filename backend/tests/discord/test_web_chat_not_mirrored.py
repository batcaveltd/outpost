"""AC5: a question asked in chat in Outpost queues no Discord message (R39)."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.chat.models import ChatMessage
from tests.chat.conftest import ScriptedModel, add_device, ask, call, say

from .conftest import connect_in_db, outbox


def test_a_question_asked_in_chat_in_outpost_queues_no_discord_message(
    db, discord_api, use_model, signed_in
):
    connect_in_db(db, discord_api, datetime.now(UTC))
    add_device(db, "Porch light plug", "54:af:97:00:00:01", "192.168.1.60", watched=False)
    db.commit()
    use_model(
        ScriptedModel(call("set_watched", device="porch light plug", watched=True), say("OK"))
    )

    question, answer = ask(signed_in, "watch the porch light plug")

    assert (question["origin"], answer["origin"]) == ("web", "web")
    assert answer["changes"]
    assert outbox(db) == []
    db.expire_all()
    assert {m.origin for m in db.scalars(select(ChatMessage))} == {"web"}
