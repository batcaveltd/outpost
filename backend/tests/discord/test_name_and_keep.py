"""AC3: Name and keep opens a form asking for a name and whether to watch the device, and
submitting it keeps the device with that name and watch choice (R25, R26)."""

from sqlalchemy import select

from app.discord.interactions import NO_NAME, handle
from app.network.models import Activity, Alert
from tests.network.conftest import at, device_for

from .conftest import (
    button_id,
    buttons,
    embed,
    interaction,
    note,
    posted_row_for,
    press,
    private_text,
    updated,
)
from .scenes import PLUG, plug_joins, plug_rejoins


def submit(db, body, name: str, watched: str, at_seconds: int, *, rows: bool = False):
    """Submit the form Name and keep opened on `body`. Discord sends each field in a label;
    with `rows`, in action rows, as older forms are sent."""
    form = press(db, body, "Name and keep", at(at_seconds))
    custom_id = form["data"]["custom_id"]
    if rows:
        components = [
            {"type": 1, "components": [{"type": 4, "custom_id": "name", "value": name}]},
            {"type": 1, "components": [{"type": 4, "custom_id": "watched", "value": watched}]},
        ]
    else:
        components = [
            {"type": 18, "component": {"type": 4, "custom_id": "name", "value": name}},
            {"type": 18, "component": {"type": 3, "custom_id": "watched", "values": [watched]}},
        ]
    row = posted_row_for(db, body)
    event = interaction(row.discord_message_id, custom_id, kind=5, components=components)
    answer = handle(db, event, at(at_seconds + 20))
    db.flush()
    assert answer is not None
    return answer


def test_name_and_keep_opens_a_form_for_a_name_and_whether_to_watch(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)

    form = press(db, body, "Name and keep", at(120))

    assert form["type"] == 9
    data = form["data"]
    assert data["title"] == "Name and keep this device"
    assert data["custom_id"] == button_id(body, "Name and keep").replace(":keep:", ":keep_form:")
    name, watch = data["components"]
    assert (name["label"], name["component"]["custom_id"]) == ("Name", "name")
    assert (watch["label"], watch["component"]["custom_id"]) == ("Watch it", "watched")
    assert [o["value"] for o in watch["component"]["options"]] == ["yes", "no"]
    # Opening the form changes nothing.
    assert device_for(db, PLUG).review_state == "new"


def test_submitting_the_form_keeps_the_device_with_its_name_unwatched(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)

    answer = submit(db, body, "Porch light plug", "no", 120)

    plug = device_for(db, PLUG)
    assert (plug.name, plug.review_state, plug.watched) == ("Porch light plug", "kept", False)
    entry = db.scalars(select(Activity).where(Activity.kind == "device_kept")).one()
    alert = db.scalars(
        select(Alert).where(Alert.kind == "new_device", Alert.sent_at.is_not(None))
    ).one()
    assert (entry.source, entry.alert_id) == ("discord", alert.id)
    edited = updated(answer)
    assert embed(edited)["title"] == "Kept as Porch light plug. Not watched."
    assert buttons(edited) == ["Undo", "Open in Outpost"]
    assert note(edited) == (
        "Kept as Porch light plug, not watched. Changed by Chris from Discord at 12:02 PM."
    )


def test_submitting_yes_keeps_the_device_watched(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)

    submit(db, body, "Porch light plug", "yes", 120, rows=True)

    plug = device_for(db, PLUG)
    assert (plug.review_state, plug.watched, plug.state) == ("kept", True, "up")


def test_a_not_recognized_device_can_be_named_and_kept_from_its_rejoin(db, discord_on, discord_api):
    body = plug_rejoins(db, discord_on, discord_api)

    submit(db, body, "Porch light plug", "no", 480)

    assert device_for(db, PLUG).review_state == "kept"


def test_a_blank_name_keeps_nothing(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)

    answer = submit(db, body, "   ", "no", 120)

    assert private_text(answer) == NO_NAME
    plug = device_for(db, PLUG)
    assert (plug.name, plug.review_state) == (None, "new")
