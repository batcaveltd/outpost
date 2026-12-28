"""AC4: the Activity filter `discord` returns daily summaries, the times Discord could not be
reached, and changes made from Discord, and nothing else (R54)."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.discord.daily_summary import write_due_summary
from app.network.devices import mute_device
from app.network.models import Activity, Alert
from tests.network.conftest import T0, Channel, at, check, configure, device_for, host

from .conftest import connect_in_db, service

URL = "/api/v1/network/activity"
PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
DUE = datetime(2026, 12, 2, 8, 0, tzinfo=UTC)


def every_kind_of_entry(db, channel, api) -> None:
    """New devices, a Down state change with its alert, a change from the web, a change from
    Discord, a period when Discord could not be reached, and a daily summary."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    for second in (60, 120, 180, 240):
        check(db, channel, second, TV_HERE)
    down = db.scalars(select(Alert).where(Alert.kind == "down")).one()
    mute_device(db, printer.id, 60, at(300), "discord", down.id)
    mute_device(db, printer.id, 0, at(360), "web")
    api.reachable = False
    check(db, channel, 420, TV_HERE, PLUG_HERE)
    service(db, api, at(421))
    api.reachable = True
    service(db, api, at(600))
    write_due_summary(db, DUE)
    db.flush()


def test_the_discord_filter_lists_summaries_unreachable_periods_and_discord_changes(
    db, signed_in, discord_api
):
    configure(db, network_range="192.168.1.0/24")
    connect_in_db(db, discord_api, T0 - timedelta(days=1))
    every_kind_of_entry(db, Channel(), discord_api)

    response = signed_in.get(URL, params={"kind": "discord"})

    assert response.status_code == 200
    body = response.json()
    assert [(e["kind"], e["source"]) for e in body["entries"]] == [
        ("daily_summary", "monitor"),
        ("discord_unreachable", "monitor"),
        ("device_muted", "discord"),
    ]
    assert body["total"] == 3
    # What the filter leaves out is there: state changes, new devices, a change from the web.
    every = {(kind, source) for kind, source in db.execute(select(Activity.kind, Activity.source))}
    assert {
        ("state_changed", "monitor"),
        ("device_new", "monitor"),
        ("device_muted", "web"),
    } <= every


def test_a_summary_entry_says_what_became_of_it_in_discord(db, signed_in, discord_api):
    configure(db, network_range="192.168.1.0/24")
    connect_in_db(db, discord_api, T0 - timedelta(days=1))
    write_due_summary(db, DUE)
    service(db, discord_api, DUE + timedelta(seconds=2))
    db.commit()

    [entry] = signed_in.get(URL, params={"kind": "discord"}).json()["entries"]

    assert entry["detail"] == "Summary for Tuesday December 1."
    assert entry["daily_summary"] == {
        "status": "posted",
        "due_at": "2026-12-02T08:00:00Z",
        "posted_at": "2026-12-02T08:00:02Z",
        "silent": False,
        "mentioned": False,
        "note": None,
    }


def test_other_entries_carry_no_summary_outcome(db, signed_in, discord_api):
    configure(db, network_range="192.168.1.0/24")
    check(db, Channel(), 0, TV_HERE)
    db.commit()

    entries = signed_in.get(URL).json()["entries"]

    assert entries and all(e["daily_summary"] is None for e in entries)


def test_an_unknown_filter_is_rejected(signed_in):
    response = signed_in.get(URL, params={"kind": "discord_only"})

    assert response.status_code == 422


def test_the_filter_needs_a_session(client):
    assert client.get(URL, params={"kind": "discord"}).status_code == 401
