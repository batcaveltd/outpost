"""AC3: a change made from the channel lists each value before and after with an Undo button,
and a request matching several devices offers one button per device and Neither and changes
nothing until one is pressed (R36, R37, R52)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.chat.models import ChatMessage
from app.discord.channel_chat import answer
from app.network.models import Activity, Device
from tests.chat.conftest import ScriptedModel, add_device, call, say

from .conftest import chat_reply_row, connect_in_db, deliver, labels, press_chat, said, updated

PLUG = "54:af:97:00:00:01"
FRONT = "9c:8e:cd:00:00:01"
DRIVEWAY = "9c:8e:cd:00:00:02"


def changes(db) -> list[Activity]:
    db.flush()
    return list(db.scalars(select(Activity).where(Activity.kind != "state_changed")))


def watch_the_plug(db, discord_api, now: datetime) -> dict[str, object]:
    add_device(db, "Porch light plug", PLUG, "192.168.1.60", watched=False)
    model = ScriptedModel(
        call("set_watched", device="porch light plug", watched=True),
        call("set_down_after", device="porch light plug", minutes=10),
        say("Done."),
    )
    answer(db, model.model, said("watch the porch light plug, 10 minutes before down"), now)
    [body] = deliver(db, discord_api, now)
    return body


def two_cameras(db, discord_api, now: datetime) -> dict[str, object]:
    add_device(db, "Front door camera", FRONT, "192.168.1.70")
    add_device(db, "Driveway camera", DRIVEWAY, "192.168.1.71")
    model = ScriptedModel(call("set_watched", device="camera", watched=False), say("Done."))
    answer(db, model.model, said("stop watching the camera"), now)
    [body] = deliver(db, discord_api, now)
    return body


def test_a_change_from_the_channel_lists_each_value_before_and_after_with_undo(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)

    body = watch_the_plug(db, discord_api, now)

    assert body["content"] == "Done. I changed Porch light plug:"
    [embed] = body["embeds"]
    assert "Alerts: ~~Not watched~~ to **Watched**" in embed["description"]
    assert "Down after: ~~the default~~ to **10 minutes**" in embed["description"]
    assert labels(body) == ["Undo", "Open in Outpost"]
    assert {(e.kind, e.source) for e in changes(db)} == {("device_changed", "discord")}


def test_undo_on_a_channel_change_restores_every_value_and_says_undone(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    body = watch_the_plug(db, discord_api, now)

    edited = updated(press_chat(db, body, "Undo", now + timedelta(minutes=1)))

    plug = db.scalars(select(Device).where(Device.name == "Porch light plug")).one()
    assert (plug.watched, plug.down_after_minutes) == (False, None)
    undos = [e for e in changes(db) if e.undoes_id is not None]
    assert len(undos) == 2 and {e.source for e in undos} == {"discord"}
    assert labels(edited) == ["Open in Outpost"]
    assert edited["embeds"][0]["footer"]["text"] == "Undone."


def test_a_request_matching_several_devices_offers_each_and_neither_and_changes_nothing(
    db, discord_api
):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)

    body = two_cameras(db, discord_api, now)

    assert (
        body["content"] == 'Two devices match "camera". Which one? I have not changed anything yet.'
    )
    *devices, neither, open_in_outpost = labels(body)
    assert sorted(devices) == ["Driveway camera", "Front door camera"]
    assert (neither, open_in_outpost) == ("Neither", "Open in Outpost")
    assert changes(db) == []
    assert all(d.watched for d in db.scalars(select(Device)))


def test_neither_changes_nothing_and_removes_the_choices(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    body = two_cameras(db, discord_api, now)

    edited = updated(press_chat(db, body, "Neither", now + timedelta(minutes=1)))

    assert changes(db) == []
    assert all(d.watched for d in db.scalars(select(Device)))
    assert labels(edited) == ["Open in Outpost"]
    assert edited["embeds"][0]["footer"]["text"] == "Neither. Nothing was changed."
    said_neither = db.scalars(select(ChatMessage).where(ChatMessage.text == "Neither")).one()
    assert (said_neither.author, said_neither.origin) == ("chris", "discord")
    assert deliver(db, discord_api, now + timedelta(minutes=1)) == []


def test_picking_a_device_changes_only_it_and_replies_with_the_change(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    body = two_cameras(db, discord_api, now)
    matches_row = chat_reply_row(db)

    edited = updated(press_chat(db, body, "Driveway camera", now + timedelta(minutes=1)))
    [reply] = deliver(db, discord_api, now + timedelta(minutes=1))

    watched = {d.name: d.watched for d in db.scalars(select(Device))}
    assert watched == {"Front door camera": True, "Driveway camera": False}
    [entry] = changes(db)
    assert entry.source == "discord"
    assert labels(edited) == ["Open in Outpost"]
    assert edited["embeds"][0]["footer"]["text"] == "Picked Driveway camera."
    assert reply["content"] == "Done. I changed Driveway camera:"
    assert "Alerts: ~~Watched~~ to **Not watched**" in reply["embeds"][0]["description"]
    assert labels(reply) == ["Undo", "Open in Outpost"]
    assert reply["message_reference"]["message_id"] == matches_row.discord_message_id


def test_a_second_press_on_an_answered_request_changes_nothing(db, discord_api):
    now = datetime.now(UTC)
    connect_in_db(db, discord_api, now)
    body = two_cameras(db, discord_api, now)
    press_chat(db, body, "Neither", now + timedelta(minutes=1))

    again = press_chat(db, body, "Driveway camera", now + timedelta(minutes=2))

    assert again["type"] == 4 and again["data"]["flags"] == 1 << 6
    assert "Nothing was changed." in again["data"]["content"]
    assert changes(db) == []
