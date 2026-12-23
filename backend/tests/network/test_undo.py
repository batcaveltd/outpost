"""AC3: Undo from chat or Activity restores every listed value and is recorded, and it is
refused with a stated reason once a value was changed again or the device removed (R47, R65).
"""

from sqlalchemy import select

from app.chat.models import ChatMessage
from app.network.models import Activity, Device

from ..chat.conftest import URL as CHAT
from ..chat.conftest import ScriptedModel, add_device, ask, call, say

BASE = "/api/v1/network"
ESP = "a4:cf:12:4f:2a:90"
PRINTER = "00:80:77:42:42:42"


def undo(client, activity_id: str, source: str | None = None):
    body = {"source": source} if source else None
    return client.post(f"{BASE}/activity/{activity_id}/undo", json=body)


def changes_in_activity(client) -> list[dict]:
    response = client.get(f"{BASE}/activity", params={"kind": "changes"})
    assert response.status_code == 200
    return response.json()["entries"]


def keep_from_chat(db, use_model, client) -> tuple[Device, dict]:
    esp = add_device(
        db, None, ESP, "192.168.1.83", state="online", watched=False, review_state="new"
    )
    db.commit()
    use_model(
        ScriptedModel(
            call("keep_device", device=ESP, name="Garage sensor", watch=True), say("Done.")
        )
    )
    _, answer = ask(client, "name the esp Garage sensor and watch it")
    return esp, answer["changes"][0]


def test_undo_from_chat_restores_every_value_and_is_recorded(db, use_model, signed_in):
    esp, change = keep_from_chat(db, use_model, signed_in)

    response = undo(signed_in, change["activity_id"], "chat")

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["undid_id"] == change["activity_id"]
    assert result["values"] == [
        {"field": "name", "before": "Garage sensor", "after": None},
        {"field": "review_state", "before": "kept", "after": "new"},
        {"field": "watched", "before": True, "after": False},
    ]
    db.expire_all()
    device = db.get_one(Device, esp.id)
    assert (device.name, device.review_state, device.watched, device.state) == (
        None,
        "new",
        False,
        "online",
    )
    recorded = db.get_one(Activity, result["entry_id"])
    assert (recorded.source, str(recorded.undoes_id)) == ("chat", change["activity_id"])
    # Undo in chat answers in chat.
    messages = signed_in.get(CHAT).json()["messages"]
    assert messages[-1]["text"].startswith("Undone.")


def test_undo_from_activity_is_recorded_with_source_web(db, signed_in):
    printer = add_device(db, "Office printer", PRINTER, "192.168.1.42")
    db.commit()
    patched = signed_in.patch(f"{BASE}/devices/{printer.id}", json={"down_after_minutes": 10})
    assert patched.status_code == 200
    [entry] = changes_in_activity(signed_in)
    assert entry["undo"] == {"available": True, "reason": None}

    response = undo(signed_in, entry["id"])

    assert response.status_code == 200, response.text
    db.expire_all()
    assert db.get_one(Device, printer.id).down_after_minutes is None
    newest, original = changes_in_activity(signed_in)
    assert newest["source"] == "web"
    assert newest["undo"] == {"available": True, "reason": None}
    assert original["undo"] == {"available": False, "reason": "Undone."}


def test_undo_is_refused_once_a_value_it_set_was_changed_again(db, use_model, signed_in):
    esp, change = keep_from_chat(db, use_model, signed_in)
    renamed = signed_in.patch(f"{BASE}/devices/{esp.id}", json={"name": "Garage door sensor"})
    assert renamed.status_code == 200

    response = undo(signed_in, change["activity_id"], "chat")

    assert response.status_code == 409
    reason = "Undo is no longer available: the name changed again."
    assert response.json()["detail"] == reason
    db.expire_all()
    assert db.get_one(Device, esp.id).name == "Garage door sensor"
    # Both chat and Activity say so instead of offering Undo.
    [message] = [m for m in signed_in.get(CHAT).json()["messages"] if m["changes"]]
    assert message["changes"][0]["undo"] == {"available": False, "reason": reason}
    kept = [e for e in changes_in_activity(signed_in) if e["id"] == change["activity_id"]]
    assert kept[0]["undo"] == {"available": False, "reason": reason}


def test_a_change_to_another_value_leaves_undo_available(db, use_model, signed_in):
    esp, change = keep_from_chat(db, use_model, signed_in)
    other = signed_in.patch(f"{BASE}/devices/{esp.id}", json={"down_after_minutes": 10})
    assert other.status_code == 200

    response = undo(signed_in, change["activity_id"], "chat")

    assert response.status_code == 200
    db.expire_all()
    assert db.get_one(Device, esp.id).down_after_minutes == 10


def test_undo_is_refused_once_the_device_was_removed(db, use_model, signed_in):
    esp, change = keep_from_chat(db, use_model, signed_in)
    assert signed_in.delete(f"{BASE}/devices/{esp.id}").status_code == 204

    response = undo(signed_in, change["activity_id"], "chat")

    assert response.status_code == 409
    reason = "Undo is no longer available: the device was removed."
    assert response.json()["detail"] == reason
    [message] = [m for m in signed_in.get(CHAT).json()["messages"] if m["changes"]]
    assert message["changes"][0]["undo"] == {"available": False, "reason": reason}


def test_an_undo_can_be_done_only_once(db, use_model, signed_in):
    _, change = keep_from_chat(db, use_model, signed_in)
    assert undo(signed_in, change["activity_id"], "chat").status_code == 200

    again = undo(signed_in, change["activity_id"], "chat")

    assert again.status_code == 409
    assert again.json()["detail"] == "Undone."


def test_undo_of_a_mute_restores_the_earlier_mute(db, signed_in):
    printer = add_device(db, "Office printer", PRINTER, "192.168.1.42")
    db.commit()
    assert (
        signed_in.post(f"{BASE}/devices/{printer.id}/mute", json={"minutes": 60}).status_code == 200
    )
    [entry] = changes_in_activity(signed_in)

    response = undo(signed_in, entry["id"])

    assert response.status_code == 200
    db.expire_all()
    assert db.get_one(Device, printer.id).muted_until is None


def test_an_entry_that_is_not_a_change_cannot_be_undone(db, signed_in):
    printer = add_device(db, "Office printer", PRINTER, "192.168.1.42")
    entry = Activity(
        at=printer.first_seen_at,
        kind="device_new",
        device_id=printer.id,
        detail="Joined.",
        source="monitor",
    )
    db.add(entry)
    db.commit()

    response = undo(signed_in, str(entry.id))

    assert response.status_code == 409
    listed = signed_in.get(f"{BASE}/activity").json()["entries"]
    assert listed[0]["undo"] is None


def test_undo_of_an_unknown_entry_is_not_found(signed_in):
    response = undo(signed_in, "00000000-0000-4000-8000-000000000000")

    assert response.status_code == 404


def test_undo_with_an_unknown_source_is_rejected(db, signed_in):
    response = undo(signed_in, "00000000-0000-4000-8000-000000000000", "phone")

    assert response.status_code == 422


def test_undo_needs_a_session(client):
    response = client.post(f"{BASE}/activity/00000000-0000-4000-8000-000000000000/undo")

    assert response.status_code == 401


def test_the_undo_message_lists_the_change_it_made(db, use_model, signed_in):
    _, change = keep_from_chat(db, use_model, signed_in)

    undo(signed_in, change["activity_id"], "chat")

    message = db.scalars(select(ChatMessage).where(ChatMessage.text.startswith("Undone."))).one()
    assert message.changes is not None
    assert message.changes[0]["values"][0] == {
        "field": "name",
        "before": "Garage sensor",
        "after": None,
    }
