from datetime import UTC, datetime

import pytest

from app.network.settings import NetworkSettingsUpdate, read_settings, update_settings

URL = "/api/v1/network/settings"

DEFAULTS = {
    "network_range": None,
    "check_interval_seconds": 60,
    "down_after_minutes": 3,
    "repeated_outage_limit": 3,
    "watch_new_devices": False,
    "alert_on_not_recognized_rejoin": True,
    "phone_notifications": True,
    "ntfy_topic_url": None,
    "quiet_hours": None,
    "chat_enabled": True,
    "retention_months": 12,
    "discord_alerts": True,
    "discord_mentions": {"down": True, "new_devices": True, "up": False, "daily_summary": False},
    "discord_show_addresses": True,
    "daily_summary_enabled": True,
    "daily_summary_time": "08:00:00",
}

VALID_CHANGES = {
    "network_range": "192.168.1.0/24",
    "check_interval_seconds": 120,
    "down_after_minutes": 10,
    "repeated_outage_limit": 5,
    "watch_new_devices": True,
    "alert_on_not_recognized_rejoin": False,
    "phone_notifications": False,
    "ntfy_topic_url": "https://ntfy.sh/outpost-home",
    "quiet_hours": {"start": "23:00:00", "end": "07:00:00"},
    "chat_enabled": False,
    "retention_months": 6,
    "discord_alerts": False,
    "discord_mentions": {"down": False, "new_devices": True, "up": True, "daily_summary": True},
    "discord_show_addresses": False,
    "daily_summary_enabled": False,
    "daily_summary_time": "07:30:00",
}

INVALID_CHANGES = [
    ("network_range", "192.168.1.5/24"),
    ("network_range", "not a range"),
    ("network_range", "10.0.0.0/8"),
    ("check_interval_seconds", 5),
    ("check_interval_seconds", "60"),
    ("down_after_minutes", 0),
    ("down_after_minutes", None),
    ("repeated_outage_limit", 0),
    ("watch_new_devices", "yes"),
    ("alert_on_not_recognized_rejoin", 1),
    ("phone_notifications", None),
    ("ntfy_topic_url", "http://ntfy.sh/outpost-home"),
    ("ntfy_topic_url", "ntfy.sh/outpost-home"),
    ("quiet_hours", {"start": "23:00", "end": "23:00"}),
    ("quiet_hours", {"start": "25:00", "end": "07:00"}),
    ("chat_enabled", "off"),
    ("retention_months", 0),
    ("retention_months", 121),
    ("discord_alerts", "on"),
    ("discord_mentions", {"down": "yes"}),
    ("discord_mentions", {"down": True, "everyone": True}),
    ("discord_show_addresses", None),
    ("daily_summary_enabled", "yes"),
    ("daily_summary_time", "8 in the morning"),
    ("daily_summary_time", None),
    ("no_such_setting", 1),
]


def test_every_setting_reads_back_its_default(signed_in):
    body = signed_in.get(URL).json()
    assert body["values"] == DEFAULTS
    assert body["changed_at"] == dict.fromkeys(DEFAULTS)


@pytest.mark.parametrize(("key", "value"), VALID_CHANGES.items())
def test_a_valid_change_is_saved_with_its_change_time(signed_in, key, value):
    before = datetime.now(UTC)
    response = signed_in.put(URL, json={key: value})
    after = datetime.now(UTC)

    assert response.status_code == 200
    body = signed_in.get(URL).json()
    assert body["values"] == {**DEFAULTS, key: value}
    changed = datetime.fromisoformat(body["changed_at"][key])
    assert before <= changed <= after
    assert all(at is None for k, at in body["changed_at"].items() if k != key)


@pytest.mark.parametrize(("key", "value"), INVALID_CHANGES)
def test_an_invalid_value_is_rejected_with_422(signed_in, key, value):
    response = signed_in.put(URL, json={key: value})
    assert response.status_code == 422
    body = signed_in.get(URL).json()
    assert body["values"] == DEFAULTS
    assert body["changed_at"] == dict.fromkeys(DEFAULTS)


def test_one_invalid_value_saves_nothing_from_the_same_request(signed_in):
    response = signed_in.put(URL, json={"down_after_minutes": 5, "retention_months": 0})
    assert response.status_code == 422
    assert signed_in.get(URL).json()["values"] == DEFAULTS


def test_an_optional_value_can_be_cleared(signed_in):
    signed_in.put(URL, json={"quiet_hours": VALID_CHANGES["quiet_hours"]})
    assert signed_in.put(URL, json={"quiet_hours": None}).status_code == 200
    assert signed_in.get(URL).json()["values"]["quiet_hours"] is None


def test_saving_an_unchanged_value_keeps_its_change_time(db):
    first = datetime(2026, 12, 1, tzinfo=UTC)
    later = datetime(2026, 12, 20, tzinfo=UTC)
    update_settings(db, NetworkSettingsUpdate(down_after_minutes=5), first)
    update_settings(db, NetworkSettingsUpdate(down_after_minutes=5, chat_enabled=False), later)

    result = read_settings(db)
    assert result.changed_at["down_after_minutes"] == first
    assert result.changed_at["chat_enabled"] == later


def test_settings_need_a_session(client):
    assert client.get(URL).status_code == 401
    assert client.put(URL, json={"chat_enabled": False}).status_code == 401
