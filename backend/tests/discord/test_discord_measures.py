"""AC5: the measures route returns the four Discord figures of R56 for the last 30 days, or
since Discord was connected if that is shorter."""

from datetime import timedelta

from sqlalchemy import delete, select

from app.discord.models import DiscordConnection, DiscordMessage, DiscordUnreachablePeriod
from app.network.activity import mark_false_alarm
from app.network.devices import mute_device
from app.network.measures import read_discord_measures
from app.network.models import Alert
from tests.network.conftest import T0, at, check, configure, device_for, host

from .conftest import DiscordApi, connect_in_db, deliver, service

URL = "/api/v1/network/measures"
PRINTER = "00:80:77:42:42:42"
PRINTER_HERE = host(PRINTER, "192.168.1.42", "Brother")
TV_HERE = host("a8:23:fe:70:70:70", "192.168.1.70", "LG")
PLUG_HERE = host("50:c7:bf:88:88:88", "192.168.1.88", "TP-Link", "HS103")
NOW = T0 + timedelta(hours=2)


def a_week_of_discord(db, channel, api) -> None:
    """The plug's alert (sent at 60 s) posted 2 seconds later and marked a false alarm from
    Discord; the printer's Down alert posted 4 seconds after it was sent; Discord unreachable
    from 601 s to 901 s, holding the printer's Up alert."""
    check(db, channel, 0, PRINTER_HERE, TV_HERE)
    # The devices first seen at T0 are known already: their alerts are not part of this.
    db.execute(delete(DiscordMessage))
    printer = device_for(db, PRINTER)
    printer.name, printer.watched, printer.state = "Office printer", True, "up"
    check(db, channel, 60, PRINTER_HERE, TV_HERE, PLUG_HERE)
    deliver(db, api, at(62))
    new = db.scalars(
        select(Alert).where(Alert.kind == "new_device", Alert.changed_at == at(60))
    ).one()
    mark_false_alarm(db, new.id, at(70), "discord")
    for second in (120, 180, 240, 300):
        check(db, channel, second, TV_HERE, PLUG_HERE)
    down = db.scalars(select(Alert).where(Alert.kind == "down")).one()
    assert down.sent_at is not None
    deliver(db, api, down.sent_at + timedelta(seconds=4))
    api.reachable = False
    check(db, channel, 600, PRINTER_HERE, TV_HERE, PLUG_HERE)
    service(db, api, at(601))
    api.reachable = True
    service(db, api, at(901))


def test_the_four_figures_count_posted_held_unreachable_and_handled(db, discord_on, discord_api):
    a_week_of_discord(db, discord_on, discord_api)

    figures = read_discord_measures(db, NOW)

    assert figures is not None
    assert figures.since == T0
    assert (figures.alerts_posted.alerts, figures.alerts_posted.median_seconds) == (2, 3)
    assert (figures.alerts_held, figures.catch_ups) == (1, 1)
    assert figures.longest_unreachable is not None
    assert figures.longest_unreachable.seconds == 300
    assert figures.longest_unreachable.started_at == at(601)
    assert figures.alerts_handled == 1


def test_a_change_from_the_channel_after_an_alert_counts_as_handled(db, discord_on, discord_api):
    a_week_of_discord(db, discord_on, discord_api)
    # A chat change in the channel to the printer, after its Down alert was posted.
    mute_device(db, device_for(db, PRINTER).id, 60, at(320), "discord")

    figures = read_discord_measures(db, NOW)

    assert figures is not None and figures.alerts_handled == 2


def test_the_window_is_the_last_30_days_when_discord_was_connected_longer_ago(db, confirmed):
    connect_in_db(db, DiscordApi(), NOW - timedelta(days=60))
    db.add_all(
        [
            # Entirely before the window: left out.
            DiscordUnreachablePeriod(
                started_at=NOW - timedelta(days=45), ended_at=NOW - timedelta(days=44)
            ),
            # Across the window's start: only the day inside counts.
            DiscordUnreachablePeriod(
                started_at=NOW - timedelta(days=31), ended_at=NOW - timedelta(days=29)
            ),
            DiscordUnreachablePeriod(
                started_at=NOW - timedelta(days=10), ended_at=NOW - timedelta(days=10, hours=-1)
            ),
        ]
    )
    db.flush()

    figures = read_discord_measures(db, NOW)

    assert figures is not None
    assert figures.since == NOW - timedelta(days=30)
    assert figures.longest_unreachable is not None
    assert figures.longest_unreachable.seconds == 86400


def test_the_window_starts_at_the_connection_when_that_is_shorter(db, confirmed):
    connect_in_db(db, DiscordApi(), NOW - timedelta(days=2))
    db.add(
        DiscordUnreachablePeriod(
            started_at=NOW - timedelta(days=10), ended_at=NOW - timedelta(days=9)
        )
    )
    db.flush()

    figures = read_discord_measures(db, NOW)

    assert figures is not None
    assert figures.since == NOW - timedelta(days=2)
    assert figures.longest_unreachable is None
    assert (figures.alerts_posted.alerts, figures.alerts_held, figures.alerts_handled) == (0, 0, 0)


def test_the_route_has_no_discord_figures_while_not_connected(signed_in):
    response = signed_in.get(URL)

    assert response.status_code == 200
    assert response.json()["discord"] is None


def test_the_route_returns_the_discord_figures_once_connected(db, signed_in):
    configure(db, network_range="192.168.1.0/24")
    connect_in_db(db, DiscordApi(), T0)
    db.commit()

    response = signed_in.get(URL)

    assert response.status_code == 200
    figures = response.json()["discord"]
    assert set(figures) == {
        "since",
        "alerts_posted",
        "alerts_held",
        "catch_ups",
        "longest_unreachable",
        "alerts_handled",
    }
    assert figures["alerts_posted"] == {"median_seconds": None, "alerts": 0}


def test_a_connection_not_yet_linked_has_no_figures(db, confirmed):
    connection = connect_in_db(db, DiscordApi(), T0)
    connection.account_id = connection.account_name = connection.connected_at = None
    db.flush()

    assert read_discord_measures(db, NOW) is None
    assert db.scalars(select(DiscordConnection)).one() is connection


def test_the_measures_route_needs_a_session(client):
    assert client.get(URL).status_code == 401
