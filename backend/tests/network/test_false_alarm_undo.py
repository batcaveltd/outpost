"""AC5 (PLAN-0002 Q5): a false alarm marked from the web writes an undoable Activity entry,
and undoing it from Activity clears it and lowers the false-alarm figure (R55, R60)."""

from datetime import timedelta

from sqlalchemy import select

from app.network.measures import read_measures
from app.network.models import Activity

from .test_measures import NOW, down_alert

URL = "/api/v1/network"


def test_a_false_alarm_marked_from_the_web_can_be_undone_from_activity(db, signed_in):
    alert = down_alert(db, NOW - timedelta(days=1), timedelta(seconds=240))
    db.commit()
    assert signed_in.post(f"{URL}/alerts/{alert.id}/false-alarm").status_code == 200
    entry = db.scalars(select(Activity).where(Activity.kind == "alert_false_alarm")).one()
    assert (entry.source, entry.alert_id) == ("web", alert.id)
    assert read_measures(db, NOW).false_alarms == 1

    shown = signed_in.get(f"{URL}/activity", params={"kind": "changes"}).json()["entries"]
    assert [(e["kind"], e["undo"]) for e in shown] == [
        ("alert_false_alarm", {"available": True, "reason": None})
    ]
    response = signed_in.post(f"{URL}/activity/{entry.id}/undo", json={"source": "web"})

    assert response.status_code == 200, response.text
    assert response.json()["values"] == [
        {"field": "false_alarm_at", "before": entry.after["false_alarm_at"], "after": None}
    ]
    db.refresh(alert)
    assert alert.false_alarm_at is None
    assert read_measures(db, NOW).false_alarms == 0


def test_marking_again_writes_no_second_entry(db, signed_in):
    alert = down_alert(db, NOW - timedelta(days=1), timedelta(seconds=240))
    db.commit()

    signed_in.post(f"{URL}/alerts/{alert.id}/false-alarm")
    signed_in.post(f"{URL}/alerts/{alert.id}/false-alarm")

    kinds = db.scalars(select(Activity.kind).where(Activity.kind == "alert_false_alarm")).all()
    assert kinds == ["alert_false_alarm"]


def test_undoing_one_alerts_false_alarm_leaves_another_of_the_same_device(db, signed_in):
    first = down_alert(db, NOW - timedelta(days=2), timedelta(seconds=240))
    second = down_alert(db, NOW - timedelta(days=1), timedelta(seconds=240))
    # The same device, so the two entries share it.
    second_entry = db.get_one(Activity, second.activity_id)
    second_entry.device_id = db.get_one(Activity, first.activity_id).device_id
    db.commit()
    signed_in.post(f"{URL}/alerts/{first.id}/false-alarm")
    signed_in.post(f"{URL}/alerts/{second.id}/false-alarm")
    first_entry = db.scalars(
        select(Activity).where(Activity.kind == "alert_false_alarm", Activity.alert_id == first.id)
    ).one()

    response = signed_in.post(f"{URL}/activity/{first_entry.id}/undo", json={"source": "web"})

    assert response.status_code == 200, response.text
    db.refresh(first)
    db.refresh(second)
    assert (first.false_alarm_at is None, second.false_alarm_at is None) == (True, False)
