"""AC5: Undo from Discord or from Activity restores every value a Discord change set
(R27, R52), and an Undo that is no longer available says why instead of being offered."""

from sqlalchemy import select

from app.discord.outbox import connected, render_row
from app.network.models import Activity, Alert
from app.network.review import KeepItem, KeepRequest, keep_devices
from app.network.settings import read_settings
from tests.network.conftest import at, device_for

from .conftest import buttons, note, outbox, posted_row_for, press, private_text, updated
from .scenes import PLUG, plug_joins, printer_down
from .test_name_and_keep import submit


def down_alert(db) -> Alert:
    return db.scalars(select(Alert).where(Alert.kind == "down")).one()


def test_undo_in_discord_takes_back_a_false_alarm(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)
    marked = updated(press(db, body, "False alarm", at(300)))

    answer = press(db, marked, "Undo", at(360))

    assert down_alert(db).false_alarm_at is None
    undo = db.scalars(select(Activity).where(Activity.undoes_id.is_not(None))).one()
    assert (undo.source, undo.alert_id) == ("discord", down_alert(db).id)
    edited = updated(answer)
    assert buttons(edited) == ["Mute 1 hour", "False alarm", "Open in Outpost"]
    assert "Undone. Changed by Chris from Discord at 12:06 PM." in note(edited)


def test_undo_in_discord_restores_every_value_a_keep_set(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)
    kept = updated(submit(db, body, "Porch light plug", "yes", 120))

    press(db, kept, "Undo", at(200))

    plug = device_for(db, PLUG)
    assert (plug.name, plug.review_state, plug.watched) == (None, "new", False)


def test_undo_from_activity_restores_a_change_made_in_discord(
    db, discord_on, discord_api, signed_in
):
    body = plug_joins(db, discord_on, discord_api)
    press(db, body, "Not recognized", at(120))
    entry = db.scalars(select(Activity).where(Activity.source == "discord")).one()

    response = signed_in.post(f"/api/v1/network/activity/{entry.id}/undo", json={"source": "web"})

    assert response.status_code == 200, response.text
    assert device_for(db, PLUG).review_state == "new"


def test_an_undo_no_longer_available_says_why(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)
    flagged = updated(press(db, body, "Not recognized", at(120)))
    plug = device_for(db, PLUG)
    keep_devices(
        db,
        KeepRequest(devices=[KeepItem(id=plug.id, name="Porch light plug", watched=False)]),
        at(150),
        "web",
    )

    answer = press(db, flagged, "Undo", at(200))

    reason = "Undo is no longer available: the review state changed again."
    assert private_text(answer) == f"{reason} Nothing was changed."
    assert plug.review_state == "kept"
    # The message is edited to say so instead of offering Undo.
    row = posted_row_for(db, body)
    assert row.edit_pending is True
    connection = connected(db)
    assert connection is not None
    shown = render_row(db, row, connection, read_settings(db).values, at(200), edit=True)
    assert buttons(shown) == ["Open in Outpost"]
    assert reason in note(shown)
    assert len(outbox(db)) == 1
