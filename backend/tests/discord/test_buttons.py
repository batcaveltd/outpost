"""AC2: each alert kind carries the buttons of R23 and R24, and a press by the linked account
changes the device, records the change with source `discord`, and edits the message to say
what changed, who did it and when (R26), with the mute's end and Unmute after Mute (R28)."""

from datetime import timedelta

from sqlalchemy import select

from app.network.models import Activity, Alert
from tests.network.conftest import at, check, device_for

from .conftest import buttons, embed, note, press, service, updated
from .scenes import PLUG, PRINTER, PRINTER_HERE, TV_HERE, plug_joins, plug_rejoins, printer_down


def discord_changes(db) -> list[Activity]:
    db.flush()
    return list(db.scalars(select(Activity).where(Activity.source == "discord")))


def test_a_down_alert_has_mute_false_alarm_and_open(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)

    assert buttons(body) == ["Mute 1 hour", "False alarm", "Open in Outpost"]


def test_a_new_device_alert_has_name_and_keep_not_recognized_and_open(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)

    assert buttons(body) == ["Name and keep", "Not recognized", "Open in Outpost"]


def test_a_not_recognized_rejoin_alert_has_name_and_keep_and_open(db, discord_on, discord_api):
    body = plug_rejoins(db, discord_on, discord_api)

    assert buttons(body) == ["Name and keep", "Open in Outpost"]


def test_mute_mutes_for_an_hour_and_the_message_offers_unmute(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)

    answer = press(db, body, "Mute 1 hour", at(300))

    printer = device_for(db, PRINTER)
    assert printer.muted_until == at(300) + timedelta(hours=1)
    [entry] = discord_changes(db)
    assert (entry.kind, entry.source) == ("device_muted", "discord")
    assert entry.alert_id == db.scalars(select(Alert).where(Alert.kind == "down")).one().id
    edited = updated(answer)
    assert embed(edited)["title"] == "Office printer is down."
    assert buttons(edited) == ["Unmute", "False alarm", "Open in Outpost"]
    assert "Muted until 1:05 PM by Chris. No message will be posted when it comes back." in (
        note(edited)
    )
    # The edit notifies no one.
    assert (edited["content"], edited["allowed_mentions"]) == ("", {"parse": []})


def test_unmute_ends_the_mute_and_offers_mute_again(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)
    muted = updated(press(db, body, "Mute 1 hour", at(300)))

    answer = press(db, muted, "Unmute", at(360))

    assert device_for(db, PRINTER).muted_until is None
    edited = updated(answer)
    assert buttons(edited) == ["Mute 1 hour", "False alarm", "Open in Outpost"]
    assert "Unmuted. Changed by Chris from Discord at 12:06 PM." in note(edited)


def test_false_alarm_marks_the_alert_and_offers_undo(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)

    answer = press(db, body, "False alarm", at(300))

    alert = db.scalars(select(Alert).where(Alert.kind == "down")).one()
    assert alert.false_alarm_at == at(300)
    [entry] = discord_changes(db)
    assert (entry.kind, entry.alert_id) == ("alert_false_alarm", alert.id)
    edited = updated(answer)
    assert buttons(edited) == ["Mute 1 hour", "Undo", "Open in Outpost"]
    assert "Marked as a false alarm. Changed by Chris from Discord at 12:05 PM." in note(edited)


def test_not_recognized_marks_the_device_and_offers_undo(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)

    answer = press(db, body, "Not recognized", at(120))

    assert device_for(db, PLUG).review_state == "not_recognized"
    [entry] = discord_changes(db)
    assert (entry.kind, entry.source) == ("device_not_recognized", "discord")
    edited = updated(answer)
    assert buttons(edited) == ["Name and keep", "Undo", "Open in Outpost"]
    assert "Marked Not recognized. Changed by Chris from Discord at 12:02 PM." in note(edited)


def test_the_alert_in_chat_says_it_was_handled_from_discord(db, discord_on, discord_api, signed_in):
    body = printer_down(db, discord_on, discord_api)
    press(db, body, "False alarm", at(300))
    entry = discord_changes(db)[0]

    response = signed_in.get("/api/v1/chat/messages")

    assert response.status_code == 200, response.text
    [alert] = [m["alert"] for m in response.json()["messages"] if m["kind"] == "alert"]
    assert alert["handled"] == {
        "activity_id": str(entry.id),
        "at": "2026-12-01T12:05:00Z",
        "text": "Marked as a false alarm.",
        "undo": {"available": True, "reason": None},
    }


def test_the_change_stays_on_the_message_when_the_device_comes_back(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)
    press(db, body, "False alarm", at(300))

    check(db, discord_on, 1020, PRINTER_HERE, TV_HERE)
    service(db, discord_api, at(1021))

    [(_, _, edited)] = discord_api.edited
    assert embed(edited)["title"] == "Office printer is back up."
    assert buttons(edited) == ["Undo", "Open in Outpost"]
    assert "Marked as a false alarm. Changed by Chris from Discord at 12:05 PM." in note(edited)
