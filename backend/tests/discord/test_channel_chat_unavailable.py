"""AC4: when the model fails the reply says chat is not available right now, when chat is off
the reply says so, and buttons work in both cases (R40, R41)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.chat.models import ChatMessage
from app.discord.channel_chat import CHAT_OFF, UNAVAILABLE, answer
from app.network.models import Alert, Device
from tests.chat.conftest import ScriptedModel, Unreachable, add_device, call, say
from tests.network.conftest import at, configure

from .conftest import connect_in_db, deliver, labels, press, press_chat, said, updated
from .scenes import printer_down


def chat_messages(db) -> int:
    db.flush()
    return (
        db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.kind != "alert"))
        or 0
    )


def test_when_the_model_does_not_answer_the_reply_says_chat_is_not_available(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)

    answer(db, Unreachable().model, said("what is down?"), now)
    [body] = deliver(db, discord_api, now)

    assert body["content"] == UNAVAILABLE
    assert body["message_reference"]["message_id"] == said("x")["id"]
    assert chat_messages(db) == 0


def test_when_the_model_answers_an_error_the_reply_says_chat_is_not_available(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)

    answer(db, ScriptedModel(status=500).model, said("what is down?"), now)
    [body] = deliver(db, discord_api, now)

    assert body["content"] == UNAVAILABLE


def test_with_chat_off_a_message_gets_one_reply_saying_so(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    configure(db, chat_enabled=False)
    model = ScriptedModel(say("Hello."))

    answer(db, model.model, said("what is down?"), now)
    [body] = deliver(db, discord_api, now)

    assert body["content"] == CHAT_OFF
    assert body["content"].startswith("Chat is off.")
    assert model.requests == []
    assert chat_messages(db) == 0


def test_alert_buttons_work_while_chat_is_off(db, discord_on, discord_api):
    configure(db, chat_enabled=False)
    body = printer_down(db, discord_on, discord_api)

    answer(db, ScriptedModel(say("Hello.")).model, said("is it down?"), at(250))
    press(db, body, "False alarm", at(300))

    alert = db.scalars(select(Alert).where(Alert.kind == "down")).one()
    assert alert.false_alarm_at == at(300)


def test_alert_buttons_work_after_the_model_did_not_answer(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)

    answer(db, Unreachable().model, said("is it down?"), at(250))
    press(db, body, "Mute 1 hour", at(300))

    muted = db.scalars(select(Device).where(Device.name == "Office printer")).one()
    assert muted.muted_until == at(300) + timedelta(hours=1)


def test_undo_on_a_channel_change_works_while_chat_is_off(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    add_device(db, "Porch light plug", "54:af:97:00:00:01", "192.168.1.60", watched=False)
    model = ScriptedModel(call("set_watched", device="porch light plug", watched=True), say("OK"))
    answer(db, model.model, said("watch the porch light plug"), now)
    [body] = deliver(db, discord_api, now)
    configure(db, chat_enabled=False)

    edited = updated(press_chat(db, body, "Undo", now + timedelta(minutes=1)))

    plug = db.scalars(select(Device).where(Device.name == "Porch light plug")).one()
    assert plug.watched is False
    assert labels(edited) == ["Open in Outpost"]
