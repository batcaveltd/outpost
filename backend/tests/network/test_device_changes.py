"""AC4: a device edit saves name, notes, watched and down-after; a later check never replaces
the typed name; a removed device's hardware address comes back as New (R36, R37, R40)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.network.checks import run_check
from app.network.models import Activity, Address, Device, StatePeriod

from .conftest import device_for, host, periods, scan

PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother", "BRN008077")


def ago(minutes: float) -> datetime:
    return datetime.now(UTC) - timedelta(minutes=minutes)


@pytest.fixture
def printer(confirmed, signed_in) -> Device:
    """A New printer found 10 minutes ago and kept, not watched."""
    run_check(confirmed, scan(PRINTER_HERE), ago(10))
    device = device_for(confirmed, PRINTER)
    response = signed_in.post(
        "/api/v1/network/review/keep",
        json={"devices": [{"id": str(device.id), "name": "Printer", "watched": False}]},
    )
    assert response.status_code == 200
    return device


def url(device: Device) -> str:
    return f"/api/v1/network/devices/{device.id}"


def test_an_edit_saves_name_notes_watched_and_down_after(printer, signed_in, confirmed):
    response = signed_in.patch(
        url(printer),
        json={
            "name": "Office printer",
            "notes": "Upstairs office, on the shelf.",
            "watched": True,
            "down_after_minutes": 10,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Office printer"
    assert body["notes"] == "Upstairs office, on the shelf."
    assert body["watched"] is True
    assert body["down_after_minutes"] == 10
    assert body["down_after_default"] == 3
    assert body["state"] == "up"
    confirmed.expire_all()
    stored = confirmed.get_one(Device, printer.id)
    assert (stored.name, stored.watched, stored.down_after_minutes) == ("Office printer", True, 10)


def test_an_edit_is_recorded_with_the_values_before_and_after(printer, signed_in, confirmed):
    signed_in.patch(url(printer), json={"name": "Office printer", "down_after_minutes": 10})

    entry = confirmed.scalars(
        select(Activity).where(Activity.device_id == printer.id, Activity.kind == "device_changed")
    ).one()
    assert entry.source == "web"
    assert entry.before == {"name": "Printer", "down_after_minutes": None}
    assert entry.after == {"name": "Office printer", "down_after_minutes": 10}


def test_only_the_values_sent_change(printer, signed_in, confirmed):
    signed_in.patch(url(printer), json={"notes": "Shelf", "down_after_minutes": 10})

    response = signed_in.patch(url(printer), json={"notes": "Desk"})

    body = response.json()
    assert (body["name"], body["notes"], body["down_after_minutes"]) == ("Printer", "Desk", 10)


def test_an_edit_that_changes_nothing_is_not_recorded(printer, signed_in, confirmed):
    response = signed_in.patch(url(printer), json={"name": "Printer", "watched": False})

    assert response.status_code == 200
    changes = confirmed.scalars(
        select(Activity).where(Activity.device_id == printer.id, Activity.kind == "device_changed")
    ).all()
    assert changes == []


def test_a_null_down_after_returns_to_the_setting(printer, signed_in):
    signed_in.patch(url(printer), json={"down_after_minutes": 10})

    body = signed_in.patch(url(printer), json={"down_after_minutes": None}).json()

    assert body["down_after_minutes"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"down_after_minutes": 0},
        {"down_after_minutes": 1441},
        {"watched": None},
        {"watched": "yes"},
        {"name": "x" * 121},
        {"notes": "x" * 2001},
        {"state": "up"},
    ],
)
def test_an_invalid_edit_is_rejected(printer, signed_in, body):
    assert signed_in.patch(url(printer), json=body).status_code == 422


def test_a_kept_device_cannot_lose_its_name(printer, signed_in, confirmed):
    response = signed_in.patch(url(printer), json={"name": "  "})

    assert response.status_code == 422
    assert response.json()["detail"] == "A kept device needs a name"


def test_editing_an_unknown_device_is_not_found(signed_in):
    response = signed_in.patch(f"/api/v1/network/devices/{uuid4()}", json={"notes": "x"})

    assert response.status_code == 404


def test_editing_needs_a_session(client):
    assert client.patch(f"/api/v1/network/devices/{uuid4()}", json={}).status_code == 401


def test_stopping_watching_an_up_device_makes_it_online(printer, signed_in, confirmed):
    signed_in.patch(url(printer), json={"watched": True})

    body = signed_in.patch(url(printer), json={"watched": False}).json()

    assert (body["state"], body["uptime"]) == ("online", None)
    assert [s for s, _, _ in periods(confirmed, printer)] == ["online", "up", "online"]


def test_stopping_watching_a_down_device_ends_the_outage(printer, signed_in, confirmed):
    signed_in.patch(url(printer), json={"watched": True})
    for minutes in (8, 6, 4):
        run_check(confirmed, scan(), ago(minutes))
    assert device_for(confirmed, PRINTER).state == "down"

    body = signed_in.patch(url(printer), json={"watched": False}).json()

    assert body["state"] == "away"
    open_periods = confirmed.scalars(
        select(StatePeriod).where(
            StatePeriod.device_id == printer.id, StatePeriod.ended_at.is_(None)
        )
    ).all()
    assert [p.state for p in open_periods] == ["away"]


def test_watching_an_away_device_starts_its_outage_when_watching_starts(confirmed, signed_in):
    run_check(confirmed, scan(PRINTER_HERE), ago(60))
    run_check(confirmed, scan(), ago(50))
    printer = device_for(confirmed, PRINTER)
    assert printer.state == "away"

    signed_in.patch(url(printer), json={"watched": True})
    assert device_for(confirmed, PRINTER).state == "away"
    run_check(confirmed, scan(), ago(-1))  # the next check, a minute from now

    states = periods(confirmed, device_for(confirmed, PRINTER))
    assert [s for s, _, _ in states] == ["online", "away", "down"]
    # Not when it went away, 50 minutes ago: the time before it was watched is no outage.
    assert ago(1) < states[-1][1] < ago(-1)


# --- The monitor never replaces Chris's name (R37) -------------------------------------------


def test_a_later_check_never_replaces_the_typed_name(printer, signed_in, confirmed):
    signed_in.patch(url(printer), json={"name": "Office printer", "notes": "Upstairs"})

    run_check(confirmed, scan(host(PRINTER, "192.168.1.43", "Brother", "BRN-NEW")), ago(1))

    body = signed_in.get(url(printer)).json()
    assert (body["name"], body["notes"]) == ("Office printer", "Upstairs")
    # What the device reports is shown separately.
    assert body["addresses"][0]["reported_name"] == "BRN-NEW"
    assert body["addresses"][0]["ip_address"] == "192.168.1.43"
    assert [h["ip_address"] for h in body["addresses"][0]["ip_history"]] == [
        "192.168.1.43",
        "192.168.1.42",
    ]


# --- Mute ------------------------------------------------------------------------------------


def test_mute_sets_when_the_mute_ends_and_is_recorded(printer, signed_in, confirmed):
    before = datetime.now(UTC)

    response = signed_in.post(f"{url(printer)}/mute", json={"minutes": 60})

    assert response.status_code == 200
    until = datetime.fromisoformat(response.json()["muted_until"])
    assert before + timedelta(minutes=60) <= until <= datetime.now(UTC) + timedelta(minutes=60)
    entry = confirmed.scalars(
        select(Activity).where(Activity.device_id == printer.id, Activity.kind == "device_muted")
    ).one()
    assert (entry.source, entry.before) == ("web", {"muted_until": None})


def test_mute_for_zero_minutes_ends_the_mute(printer, signed_in):
    signed_in.post(f"{url(printer)}/mute", json={"minutes": 60})

    response = signed_in.post(f"{url(printer)}/mute", json={"minutes": 0})

    assert response.json()["muted_until"] is None


@pytest.mark.parametrize("minutes", [-1, 7 * 24 * 60 + 1])
def test_a_mute_outside_a_week_is_rejected(printer, signed_in, minutes):
    assert signed_in.post(f"{url(printer)}/mute", json={"minutes": minutes}).status_code == 422


def test_muting_an_unknown_device_is_not_found(signed_in):
    response = signed_in.post(f"/api/v1/network/devices/{uuid4()}/mute", json={"minutes": 60})

    assert response.status_code == 404


# --- Remove (R40) ----------------------------------------------------------------------------


def test_a_removed_devices_hardware_address_comes_back_as_new(printer, signed_in, confirmed):
    signed_in.patch(url(printer), json={"name": "Office printer", "watched": True})

    response = signed_in.delete(url(printer))

    assert response.status_code == 204
    assert signed_in.get(url(printer)).status_code == 404
    assert not confirmed.scalars(select(Address).where(Address.hardware_address == PRINTER)).all()

    run_check(confirmed, scan(PRINTER_HERE), ago(1))

    again = device_for(confirmed, PRINTER)
    assert again.id != printer.id
    assert (again.review_state, again.name, again.watched) == ("new", None, False)
    assert [s for s, _, _ in periods(confirmed, again)] == ["online"]


def test_a_removal_is_recorded_after_the_device_is_gone(printer, signed_in, confirmed):
    signed_in.delete(url(printer))

    entry = confirmed.scalars(select(Activity).where(Activity.kind == "device_removed")).one()
    assert entry.device_id is None
    assert entry.source == "web"
    assert entry.before["name"] == "Printer"
    assert entry.before["hardware_addresses"] == [PRINTER]


def test_removing_an_unknown_device_is_not_found(signed_in):
    assert signed_in.delete(f"/api/v1/network/devices/{uuid4()}").status_code == 404


def test_removing_needs_a_session(client):
    assert client.delete(f"/api/v1/network/devices/{uuid4()}").status_code == 401
