"""AC2: a change from chat lists each value before and after and is recorded with source chat,
and a request that matches several devices lists them and changes nothing (R46–R48)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.network.models import Activity, Device

from .conftest import URL, ScriptedModel, add_device, ask, call, say

ESP = "a4:cf:12:4f:2a:90"


def chat_changes(db) -> list[Activity]:
    db.expire_all()
    return list(db.scalars(select(Activity).where(Activity.source == "chat")))


def test_keeping_a_new_device_from_chat_lists_each_value_and_records_source_chat(
    db, use_model, signed_in
):
    esp = add_device(
        db, None, ESP, "192.168.1.83", state="online", watched=False, review_state="new"
    )
    use_model(
        ScriptedModel(
            call("keep_device", device="192.168.1.83", name="Garage sensor", watch=True),
            say("Done."),
        )
    )

    _, answer = ask(signed_in, "the esp thing is the garage sensor. name it and watch it")

    assert answer["text"] == "Done. I changed Garage sensor:"
    [change] = answer["changes"]
    assert change["device_id"] == str(esp.id)
    assert change["values"] == [
        {"field": "name", "before": None, "after": "Garage sensor"},
        {"field": "review_state", "before": "new", "after": "kept"},
        {"field": "watched", "before": False, "after": True},
    ]
    assert change["undo"] == {"available": True, "reason": None}
    [entry] = chat_changes(db)
    assert (entry.kind, entry.source, str(entry.id)) == (
        "device_kept",
        "chat",
        change["activity_id"],
    )
    device = db.get_one(Device, esp.id)
    assert (device.name, device.review_state, device.watched) == ("Garage sensor", "kept", True)


def test_each_r46_change_is_recorded_with_source_chat(db, use_model, signed_in):
    add_device(db, "Office printer", "00:80:77:42:42:42", "192.168.1.42")
    add_device(db, None, ESP, "192.168.1.83", watched=False, review_state="new")
    use_model(
        ScriptedModel(
            call("rename_device", device="office printer", name="Printer"),
            call("set_down_after", device="Printer", minutes=10),
            call("set_watched", device="Printer", watched=False),
            call("mute_device", device="Printer", minutes=60),
            call("mark_not_recognized", device=ESP),
            say("Done."),
        )
    )

    _, answer = ask(signed_in, "rename, slow, unwatch and mute the printer; flag the esp")

    fields = [value["field"] for change in answer["changes"] for value in change["values"]]
    assert fields == ["name", "down_after_minutes", "watched", "muted_until", "review_state"]
    assert {e.kind for e in chat_changes(db)} == {
        "device_changed",
        "device_muted",
        "device_not_recognized",
    }
    assert len(chat_changes(db)) == 5


def test_a_request_matching_several_devices_lists_them_and_changes_nothing(
    db, use_model, signed_in
):
    front = add_device(db, "Front door camera", "00:00:00:00:00:61", "192.168.1.61")
    drive = add_device(db, "Driveway camera", "00:00:00:00:00:62", "192.168.1.62")
    model = use_model(
        ScriptedModel(call("set_watched", device="camera", watched=False), say("Done."))
    )

    _, answer = ask(signed_in, "stop watching the camera")

    assert (
        answer["text"] == 'Two devices match "camera". Which one? I have not changed anything yet.'
    )
    assert answer["changes"] == []
    assert {d["id"] for d in answer["matches"]["devices"]} == {str(front.id), str(drive.id)}
    assert answer["matches"]["picked"] is None
    assert chat_changes(db) == []
    assert db.get_one(Device, front.id).watched and db.get_one(Device, drive.id).watched
    # The turn ends at the matches: the model is not asked again.
    assert len(model.requests) == 1


def test_a_device_the_model_chose_among_several_found_is_not_changed(db, use_model, signed_in):
    front = add_device(db, "Front door camera", "00:00:00:00:00:61", "192.168.1.61")
    drive = add_device(db, "Driveway camera", "00:00:00:00:00:62", "192.168.1.62")
    use_model(
        ScriptedModel(
            call("find_device", text="camera"),
            call("set_watched", device="Front door camera", watched=False),
            say("Done."),
        )
    )

    _, answer = ask(signed_in, "stop watching the camera")

    assert answer["text"].startswith('Two devices match "camera".')
    assert {d["id"] for d in answer["matches"]["devices"]} == {str(front.id), str(drive.id)}
    assert answer["changes"] == []
    assert chat_changes(db) == []


def test_a_device_chris_named_among_several_found_is_changed(db, use_model, signed_in):
    front = add_device(db, "Front door camera", "00:00:00:00:00:61", "192.168.1.61")
    add_device(db, "Driveway camera", "00:00:00:00:00:62", "192.168.1.62")
    use_model(
        ScriptedModel(
            call("find_device", text="camera"),
            call("set_watched", device="Front door camera", watched=False),
            say("Done."),
        )
    )

    _, answer = ask(signed_in, "stop watching the front door camera")

    assert answer["matches"] is None
    assert [c["device_id"] for c in answer["changes"]] == [str(front.id)]


def test_picking_a_match_makes_the_change_on_that_device_only(db, use_model, signed_in):
    front = add_device(db, "Front door camera", "00:00:00:00:00:61", "192.168.1.61")
    drive = add_device(db, "Driveway camera", "00:00:00:00:00:62", "192.168.1.62")
    use_model(ScriptedModel(call("set_watched", device="camera", watched=False)))
    _, matches = ask(signed_in, "stop watching the camera")

    response = signed_in.post(f"{URL}/{matches['id']}/pick", json={"device_id": str(drive.id)})

    assert response.status_code == 200, response.text
    said, answer = response.json()["messages"]
    assert said["text"] == "Driveway camera, 192.168.1.62"
    assert answer["changes"][0]["values"] == [{"field": "watched", "before": True, "after": False}]
    db.expire_all()
    assert db.get_one(Device, front.id).watched is True
    assert db.get_one(Device, drive.id).watched is False


def test_a_request_can_be_picked_only_once(db, use_model, signed_in):
    add_device(db, "Front door camera", "00:00:00:00:00:61", "192.168.1.61")
    drive = add_device(db, "Driveway camera", "00:00:00:00:00:62", "192.168.1.62")
    use_model(ScriptedModel(call("set_watched", device="camera", watched=False)))
    _, matches = ask(signed_in, "stop watching the camera")
    pick = f"{URL}/{matches['id']}/pick"
    assert signed_in.post(pick, json={"device_id": str(drive.id)}).status_code == 200

    again = signed_in.post(pick, json={"device_id": str(drive.id)})

    assert again.status_code == 409


def test_picking_a_device_that_was_not_listed_is_refused(db, use_model, signed_in):
    add_device(db, "Front door camera", "00:00:00:00:00:61", "192.168.1.61")
    add_device(db, "Driveway camera", "00:00:00:00:00:62", "192.168.1.62")
    other = add_device(db, "NAS", "00:11:32:aa:bb:cc", "192.168.1.10")
    use_model(ScriptedModel(call("set_watched", device="camera", watched=False)))
    _, matches = ask(signed_in, "stop watching the camera")
    db.commit()

    response = signed_in.post(f"{URL}/{matches['id']}/pick", json={"device_id": str(other.id)})

    assert response.status_code == 409
    assert db.get_one(Device, other.id).watched is True


def test_picking_for_an_unknown_request_is_not_found(use_model, signed_in):
    response = signed_in.post(
        f"{URL}/00000000-0000-4000-8000-000000000000/pick",
        json={"device_id": "00000000-0000-4000-8000-000000000001"},
    )

    assert response.status_code == 404


def test_a_change_the_rules_refuse_is_reported_to_the_model_and_changes_nothing(
    db, use_model, signed_in
):
    printer = add_device(db, "Office printer", "00:80:77:42:42:42", "192.168.1.42")
    model = use_model(
        ScriptedModel(
            call("set_down_after", device="Office printer", minutes=5000),
            say("I could not set that."),
        )
    )

    _, answer = ask(signed_in, "set the printer's down-after to 5000 minutes")

    assert "error" in model.tool_results()[0]
    assert answer["changes"] == []
    assert db.get_one(Device, printer.id).down_after_minutes is None


def test_a_mute_from_chat_sets_the_mute_end(db, use_model, signed_in):
    printer = add_device(db, "Office printer", "00:80:77:42:42:42", "192.168.1.42")
    use_model(ScriptedModel(call("mute_device", device="printer", minutes=60), say("Done.")))
    before = datetime.now(UTC)

    _, answer = ask(signed_in, "mute the printer for an hour")

    [value] = answer["changes"][0]["values"]
    assert value["field"] == "muted_until" and value["before"] is None
    until = db.get_one(Device, printer.id).muted_until
    assert until is not None and until - before >= timedelta(minutes=60)
