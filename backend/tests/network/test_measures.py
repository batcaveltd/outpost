"""AC3: the measures endpoint returns the five R60 figures, with Not recognized devices left out
of the waiting count."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.network.measures import read_measures
from app.network.models import Activity, Alert, Device, NoDataPeriod

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
URL = "/api/v1/network/measures"


def device(db, review_state: str = "kept", first_seen: datetime = NOW) -> Device:
    found = Device(
        review_state=review_state,
        watched=review_state == "kept",
        first_seen_at=first_seen,
        last_seen_at=first_seen,
        state="up" if review_state == "kept" else "online",
    )
    db.add(found)
    db.flush()
    return found


def down_alert(
    db,
    outage_start: datetime,
    sent_after: timedelta | None,
    kind: str = "down",
    false_alarm: bool = False,
) -> Alert:
    """An outage that started at `outage_start` and its alert, sent `sent_after` later (or not
    sent when None)."""
    owner = device(db)
    counted = outage_start + timedelta(minutes=3)
    entry = Activity(
        at=counted,
        kind="state_changed",
        device_id=owner.id,
        detail="Stopped answering.",
        source="monitor",
        before={"state": "up"},
        after={"state": "down", "since": outage_start.isoformat()},
    )
    db.add(entry)
    db.flush()
    sent_at = outage_start + sent_after if sent_after is not None else None
    alert = Alert(
        activity_id=entry.id,
        kind=kind,
        text="Office printer is down.",
        changed_at=counted,
        sent_at=sent_at,
        reason_not_sent=None if sent_at else "No alert. Muted until 1:00 PM.",
        combined_count=4 if kind == "repeated" else None,
        false_alarm_at=sent_at if false_alarm else None,
    )
    db.add(alert)
    db.flush()
    return alert


def new_device_alert(db, first_seen: datetime, sent_after: timedelta) -> Alert:
    owner = device(db, "new", first_seen)
    entry = Activity(
        at=first_seen, kind="device_new", device_id=owner.id, detail="Joined.", source="monitor"
    )
    db.add(entry)
    db.flush()
    alert = Alert(
        activity_id=entry.id,
        kind="new_device",
        text="A new device joined.",
        changed_at=first_seen,
        sent_at=first_seen + sent_after,
    )
    db.add(alert)
    db.flush()
    return alert


def test_time_to_a_down_alert_is_the_middle_value_from_outage_start(db):
    day = NOW - timedelta(days=2)
    down_alert(db, day, timedelta(seconds=240))
    down_alert(db, day, timedelta(seconds=600))
    down_alert(db, day, timedelta(seconds=250), kind="repeated")
    down_alert(db, day, None)  # not sent: not counted
    down_alert(db, NOW - timedelta(days=31), timedelta(seconds=10))  # before the window

    figure = read_measures(db, NOW).down_alert

    assert figure.alerts == 3
    assert figure.median_seconds == 250


def test_time_to_a_new_device_alert_counts_from_first_seen(db):
    new_device_alert(db, NOW - timedelta(days=1), timedelta(seconds=40))
    new_device_alert(db, NOW - timedelta(days=3), timedelta(seconds=60))

    figure = read_measures(db, NOW).new_device_alert

    assert figure.alerts == 2
    assert figure.median_seconds == 50


def test_with_no_alerts_the_times_are_empty(db):
    measures = read_measures(db, NOW)

    assert measures.down_alert.median_seconds is None
    assert measures.new_device_alert.median_seconds is None
    assert (measures.false_alarms, measures.alerts_sent) == (0, 0)


def test_false_alarms_are_counted_out_of_alerts_sent_leaving_out_test_alerts(db):
    day = NOW - timedelta(days=1)
    down_alert(db, day, timedelta(seconds=240), false_alarm=True)
    down_alert(db, day, timedelta(seconds=240))
    down_alert(db, day, None)
    new_device_alert(db, day, timedelta(seconds=30))
    db.add(Alert(kind="test", text="Test alert.", changed_at=day, sent_at=day))
    db.flush()

    measures = read_measures(db, NOW)

    assert (measures.false_alarms, measures.alerts_sent) == (1, 3)


def test_a_false_alarm_marked_in_discord_counts_and_its_undo_takes_it_back(db):
    """PRD-0002 R55: Discord's False alarm button calls the same function, with its source."""
    from app.network.activity import mark_false_alarm
    from app.network.undo import undo_change

    day = NOW - timedelta(days=1)
    alert = down_alert(db, day, timedelta(seconds=240))
    down_alert(db, day, timedelta(seconds=240))

    mark_false_alarm(db, alert.id, day + timedelta(minutes=10), "discord")
    assert (read_measures(db, NOW).false_alarms, read_measures(db, NOW).alerts_sent) == (1, 2)

    entry = db.scalars(select(Activity).where(Activity.kind == "alert_false_alarm")).one()
    assert entry.source == "discord"
    undo_change(db, entry.id, day + timedelta(minutes=20), "discord")
    assert read_measures(db, NOW).false_alarms == 0


def test_no_data_minutes_count_only_the_part_inside_the_window(db):
    since = NOW - timedelta(days=30)
    db.add_all(
        [
            # 22 minutes inside the window.
            NoDataPeriod(
                reason="monitor_off",
                started_at=NOW - timedelta(days=2),
                ended_at=NOW - timedelta(days=2) + timedelta(minutes=22),
            ),
            # Began 10 minutes before the window: 5 minutes inside.
            NoDataPeriod(
                reason="monitor_off",
                started_at=since - timedelta(minutes=10),
                ended_at=since + timedelta(minutes=5),
            ),
            # Still open, for the last 4 minutes.
            NoDataPeriod(reason="gateway_silent", started_at=NOW - timedelta(minutes=4)),
            # Wholly before the window.
            NoDataPeriod(
                reason="monitor_off",
                started_at=since - timedelta(days=1),
                ended_at=since - timedelta(hours=23),
            ),
        ]
    )
    db.flush()

    no_data = read_measures(db, NOW).no_data

    assert no_data.minutes == 31
    assert no_data.periods == 3


def test_waiting_for_review_counts_new_devices_and_leaves_out_not_recognized(db):
    oldest = NOW - timedelta(days=3)
    device(db, "new", oldest)
    device(db, "new", NOW - timedelta(days=1))
    device(db, "not_recognized", NOW - timedelta(days=9))
    device(db, "kept", NOW - timedelta(days=9))

    review = read_measures(db, NOW).review

    assert review.waiting == 2
    assert review.oldest_since == oldest


def test_the_endpoint_returns_the_five_figures(db, signed_in):
    device(db, "new")
    device(db, "not_recognized")
    db.commit()

    response = signed_in.get(URL)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["window_days"] == 30
    assert body["down_alert"] == {"median_seconds": None, "alerts": 0}
    assert body["new_device_alert"] == {"median_seconds": None, "alerts": 0}
    assert (body["false_alarms"], body["alerts_sent"]) == (0, 0)
    assert body["no_data"] == {"minutes": 0, "periods": 0}
    assert body["review"]["waiting"] == 1


def test_the_endpoint_needs_a_session(client):
    assert client.get(URL).status_code == 401


def test_the_endpoint_answers_only_get(signed_in):
    assert signed_in.post(URL).status_code == 405
