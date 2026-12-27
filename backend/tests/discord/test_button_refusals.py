"""AC4: a press by any other account (R29), on a removed device, or for an action that no
longer applies (R30) gets an answer only the presser sees, and changes nothing."""

from sqlalchemy import func, select

from app.discord.interactions import NOT_OWNER, OTHER_CHANNEL, REMOVED, handle
from app.network.devices import mute_device, remove_device
from app.network.models import Activity, Alert
from app.network.review import KeepItem, KeepRequest, keep_devices
from tests.network.conftest import at, device_for

from .conftest import GENERAL, SAM, button_id, interaction, outbox, press, private_text
from .scenes import PLUG, PRINTER, plug_joins, printer_down


def changes(db) -> int:
    db.flush()
    return db.scalar(select(func.count()).select_from(Activity).where(Activity.source != "monitor"))


def test_a_press_by_another_account_changes_nothing(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)

    answer = press(db, body, "Mute 1 hour", at(300), user=SAM)

    assert private_text(answer) == NOT_OWNER
    assert device_for(db, PRINTER).muted_until is None
    assert changes(db) == 0


def test_a_press_in_another_channel_changes_nothing(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)

    answer = press(db, body, "False alarm", at(300), channel_id=GENERAL)

    assert private_text(answer) == OTHER_CHANNEL
    assert db.scalars(select(Alert).where(Alert.kind == "down")).one().false_alarm_at is None


def test_a_press_on_a_removed_device_says_so(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)
    [row] = outbox(db)
    message_id, mute = row.discord_message_id, button_id(body, "Mute 1 hour")
    remove_device(db, device_for(db, PRINTER).id, at(280), "web")
    db.flush()

    answer = handle(db, interaction(message_id, mute), at(300))

    assert answer is not None
    assert private_text(answer) == REMOVED
    assert changes(db) == 1  # the removal only


def test_mute_on_a_device_already_muted_says_until_when(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)
    printer = device_for(db, PRINTER)
    mute_device(db, printer.id, 30, at(250), "web")

    answer = press(db, body, "Mute 1 hour", at(300))

    assert (
        private_text(answer)
        == "Office printer is already muted until 12:34 PM. Nothing was changed."
    )
    assert printer.muted_until == at(250 + 30 * 60)
    assert changes(db) == 1
    # The message is edited to show the device as it is now.
    assert outbox(db)[0].edit_pending is True


def test_name_and_keep_on_a_device_already_kept_says_as_what(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)
    plug = device_for(db, PLUG)
    keep_devices(
        db,
        KeepRequest(devices=[KeepItem(id=plug.id, name="Porch light plug", watched=False)]),
        at(76),
        "web",
    )

    answer = press(db, body, "Name and keep", at(120))

    assert private_text(answer) == (
        "This device was already kept as Porch light plug at 12:01 PM. Nothing was changed."
    )


def test_not_recognized_on_a_kept_device_changes_nothing(db, discord_on, discord_api):
    body = plug_joins(db, discord_on, discord_api)
    plug = device_for(db, PLUG)
    keep_devices(
        db,
        KeepRequest(devices=[KeepItem(id=plug.id, name="Porch light plug", watched=False)]),
        at(76),
        "web",
    )

    answer = press(db, body, "Not recognized", at(120))

    assert private_text(answer).startswith("This device was already kept as Porch light plug")
    assert plug.review_state == "kept"


def test_false_alarm_on_an_alert_already_marked_one_says_when(db, discord_on, discord_api):
    body = printer_down(db, discord_on, discord_api)
    alert = db.scalars(select(Alert).where(Alert.kind == "down")).one()
    alert.false_alarm_at = at(250)

    answer = press(db, body, "False alarm", at(300))

    assert private_text(answer) == (
        "This alert was already marked a false alarm at 12:04 PM. Nothing was changed."
    )
    assert alert.false_alarm_at == at(250)


def test_a_button_outpost_did_not_make_changes_nothing(db, discord_on, discord_api):
    printer_down(db, discord_on, discord_api)
    [row] = outbox(db)

    answer = handle(db, interaction(row.discord_message_id, "someone:else:button"), at(300))

    assert answer is not None
    assert private_text(answer).startswith("Outpost does not know this button.")
