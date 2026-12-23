"""AC5: with chat off or the model unreachable, questions return 409 or 503, every other route
works, alerts still reach the channel, and alerts stored meanwhile appear in the history with
their original time (R50, R64)."""

import pytest
from sqlalchemy import select

from app.chat.models import ChatMessage
from app.network.models import Device

from ..network.conftest import Channel, at, check, configure, device_for, host
from .conftest import URL, ScriptedModel, Unreachable, add_device, call, say

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")


@pytest.fixture
def chat_off(db, signed_in):
    configure(db, chat_enabled=False)
    db.commit()
    return db


def test_with_chat_off_questions_and_history_answer_409(chat_off, use_model, signed_in):
    model = use_model(ScriptedModel(say("Hello")))

    asked = signed_in.post(URL, json={"text": "what is down?"})
    history = signed_in.get(URL)
    picked = signed_in.post(
        f"{URL}/00000000-0000-4000-8000-000000000000/pick",
        json={"device_id": "00000000-0000-4000-8000-000000000001"},
    )

    assert asked.status_code == 409
    assert asked.json()["detail"] == "Chat is off. Turn it on in Settings."
    assert history.status_code == 409
    assert picked.status_code == 409
    assert model.requests == []


def test_with_chat_off_a_command_changes_nothing(chat_off, use_model, signed_in):
    printer = add_device(chat_off, "Office printer", PRINTER, "192.168.1.42")
    chat_off.commit()
    use_model(ScriptedModel(call("set_watched", device="printer", watched=False)))

    assert signed_in.post(URL, json={"text": "stop watching the printer"}).status_code == 409

    chat_off.expire_all()
    assert chat_off.get_one(Device, printer.id).watched is True


def test_with_the_model_unreachable_a_question_answers_503_and_is_not_stored(
    db, use_model, signed_in
):
    use_model(Unreachable())

    response = signed_in.post(URL, json={"text": "what is down?"})

    assert response.status_code == 503
    assert "could not be reached" in response.json()["detail"]
    assert db.scalars(select(ChatMessage).where(ChatMessage.kind == "question")).all() == []


def test_a_model_server_error_answers_503(use_model, signed_in):
    use_model(ScriptedModel(status=500))

    assert signed_in.post(URL, json={"text": "what is down?"}).status_code == 503


def test_a_model_that_is_not_pulled_answers_503_saying_how_to_pull_it(use_model, signed_in):
    # Ollama answers 404 for a model it does not have.
    use_model(ScriptedModel(status=404))

    response = signed_in.post(URL, json={"text": "what is down?"})

    assert response.status_code == 503
    assert "docker compose exec ollama ollama pull qwen3:8b" in response.json()["detail"]


@pytest.mark.parametrize("off", ["chat_off", "unreachable"])
def test_every_other_route_works_without_chat(off, db, use_model, signed_in):
    if off == "chat_off":
        configure(db, chat_enabled=False)
    else:
        use_model(Unreachable())
    printer = add_device(db, "Office printer", PRINTER, "192.168.1.42")
    db.commit()
    base = "/api/v1/network"

    for path in (
        "/overview",
        "/devices",
        f"/devices/{printer.id}",
        "/review",
        "/activity",
        "/settings",
        "/monitor",
    ):
        assert signed_in.get(base + path).status_code == 200, path
    assert (
        signed_in.patch(f"{base}/devices/{printer.id}", json={"name": "Printer"}).status_code == 200
    )
    assert (
        signed_in.post(f"{base}/devices/{printer.id}/mute", json={"minutes": 60}).status_code == 200
    )


def test_alerts_sent_while_chat_is_off_reach_the_channel_and_appear_later_at_their_time(
    db, signed_in
):
    configure(db, network_range="192.168.1.0/24", ntfy_topic_url="https://ntfy.example/t")
    configure(db, chat_enabled=False)
    channel = Channel()
    check(db, channel, 0, PRINTER_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second)
    assert [title for _, title, _ in channel.posts] == ["Office printer is down"]
    db.commit()
    assert signed_in.get(URL).status_code == 409

    turned_on = signed_in.put("/api/v1/network/settings", json={"chat_enabled": True})
    assert turned_on.status_code == 200
    history = signed_in.get(URL)

    assert history.status_code == 200
    [alert] = [m for m in history.json()["messages"] if m["kind"] == "alert"]
    assert alert["text"].startswith("Office printer is down.")
    assert alert["at"].replace("Z", "+00:00") == at(240).isoformat()
    assert alert["alert"]["device_id"] == str(printer.id)
    # Turning chat back on sends nothing to the channel again.
    assert len(channel.posts) == 1
