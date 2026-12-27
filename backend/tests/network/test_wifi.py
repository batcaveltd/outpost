"""The WiFi network of each device, read from a UniFi controller stubbed at the HTTP boundary."""

import json
import logging

import httpx
import pytest

from app.config import Settings
from app.network.monitor import tick
from app.network.wifi import RETRY_SECONDS, UnifiWifi, WifiError, build_wifi_source, parse_clients

from .conftest import RecordingScanner, at, host, scan

LAMP = "a4:cf:12:4f:2a:90"
SWITCH = "00:11:32:aa:20:10"
LAMP_HERE = host(LAMP, "192.168.1.83")
SWITCH_HERE = host(SWITCH, "192.168.1.10")
PASSWORD = "not-a-real-password"


class Controller:
    """Answers the two calls. `expire()` ends the session, as the real one does in time."""

    def __init__(self) -> None:
        self.clients = [
            {"mac": LAMP.upper(), "essid": "IoT", "is_wired": False},
            {"mac": SWITCH, "is_wired": True},
        ]
        self.login_status = 200
        self.calls: list[str] = []
        self.session = 0

    def expire(self) -> None:
        self.session += 1

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(f"{request.method} {request.url.path}")
        if request.url.path == "/api/login":
            if self.login_status != 200:
                return httpx.Response(self.login_status)
            assert json.loads(request.content) == {"username": "outpost", "password": PASSWORD}
            return httpx.Response(200, headers={"Set-Cookie": f"unifises=s{self.session}"})
        if request.headers.get("Cookie") != f"unifises=s{self.session}":
            return httpx.Response(401)
        return httpx.Response(200, json={"meta": {"rc": "ok"}, "data": self.clients})


@pytest.fixture
def controller() -> Controller:
    return Controller()


@pytest.fixture
def clock() -> list[float]:
    return [0.0]


@pytest.fixture
def wifi(controller, clock) -> UnifiWifi:
    client = httpx.Client(
        base_url="https://unifi.example", transport=httpx.MockTransport(controller.handle)
    )
    return UnifiWifi(client, "outpost", PASSWORD, monotonic=lambda: clock[0])


def test_it_signs_in_once_and_reads_the_wifi_clients(wifi, controller):
    assert wifi.read() == {LAMP: "IoT"}
    assert wifi.read() == {LAMP: "IoT"}
    assert controller.calls == [
        "POST /api/login",
        "GET /api/s/default/stat/sta",
        "GET /api/s/default/stat/sta",
    ]


def test_it_signs_in_again_when_the_session_ran_out(wifi, controller):
    wifi.read()
    controller.expire()
    assert wifi.read() == {LAMP: "IoT"}


def test_a_refused_sign_in_waits_and_never_logs_the_password(wifi, controller, clock, caplog):
    controller.login_status = 400
    with caplog.at_level(logging.DEBUG):
        assert wifi.read() is None
        assert wifi.read() is None
    assert controller.calls == ["POST /api/login"]
    assert "400" in caplog.text and PASSWORD not in caplog.text

    controller.login_status = 200
    clock[0] = RETRY_SECONDS
    assert wifi.read() == {LAMP: "IoT"}


def test_an_unreachable_controller_gives_nothing():
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    client = httpx.Client(base_url="https://unifi.example", transport=httpx.MockTransport(refuse))
    assert UnifiWifi(client, "outpost", PASSWORD).read() is None


def test_odd_rows_are_skipped_and_an_odd_list_is_an_error():
    rows = [None, {}, {"mac": "nope", "essid": "IoT"}, {"mac": LAMP}, {"mac": LAMP, "essid": "IoT"}]
    assert parse_clients({"data": rows}) == {LAMP: "IoT"}
    with pytest.raises(WifiError):
        parse_clients({"data": None})


def test_it_is_off_without_a_url_or_a_full_account():
    def settings(**values: str) -> Settings:
        return Settings(database_url="postgresql://unused", **values)

    assert build_wifi_source(settings()) is None
    assert build_wifi_source(settings(unifi_url="https://unifi.example")) is None
    full = settings(
        unifi_url="https://unifi.example", unifi_username="outpost", unifi_password=PASSWORD
    )
    assert build_wifi_source(full) is not None
    assert PASSWORD not in repr(full)


def networks(client) -> dict[str, str | None]:
    body = client.get("/api/v1/network/devices").json()
    return {row["hardware_address"]: row["ssid"] for row in body["devices"]}


def test_a_check_records_the_network_of_each_device_that_answered(
    confirmed, signed_in, wifi, controller
):
    before = signed_in.get("/api/v1/network/devices").json()
    assert before["wifi_read_at"] is None

    tick(confirmed, RecordingScanner(scan(LAMP_HERE, SWITCH_HERE)), lambda: at(0), wifi)
    found = networks(signed_in)
    assert (found[LAMP], found[SWITCH]) == ("IoT", None)

    # It moves to another network; then it goes silent and keeps the last one.
    controller.clients = [{"mac": LAMP, "essid": "Home", "is_wired": False}]
    tick(confirmed, RecordingScanner(scan(LAMP_HERE)), lambda: at(60), wifi)
    assert networks(signed_in)[LAMP] == "Home"
    controller.clients = []
    tick(confirmed, RecordingScanner(scan()), lambda: at(120), wifi)
    assert networks(signed_in)[LAMP] == "Home"

    # Back on a cable.
    tick(confirmed, RecordingScanner(scan(LAMP_HERE)), lambda: at(180), wifi)
    assert networks(signed_in)[LAMP] is None


def test_a_failed_read_leaves_the_check_and_the_last_network(
    confirmed, signed_in, wifi, controller
):
    tick(confirmed, RecordingScanner(scan(LAMP_HERE)), lambda: at(0), wifi)
    controller.expire()
    controller.login_status = 400

    result = tick(confirmed, RecordingScanner(scan(LAMP_HERE)), lambda: at(60), wifi)

    assert result == "checked"
    assert networks(signed_in)[LAMP] == "IoT"
    body = signed_in.get("/api/v1/network/devices").json()
    assert body["wifi_read_at"].startswith("2026-12-01T12:00:00")
    assert all(row["answered_last_check"] for row in body["devices"])


def test_the_controller_is_not_asked_when_the_router_is_silent(confirmed, wifi, controller):
    tick(confirmed, RecordingScanner(scan(router=False)), lambda: at(0), wifi)
    assert controller.calls == []


def test_the_device_list_can_be_searched_by_network(confirmed, signed_in, wifi):
    tick(confirmed, RecordingScanner(scan(LAMP_HERE, SWITCH_HERE)), lambda: at(0), wifi)
    body = signed_in.get("/api/v1/network/devices", params={"q": "iot"}).json()
    assert [row["hardware_address"] for row in body["devices"]] == [LAMP]
    device = signed_in.get(f"/api/v1/network/devices/{body['devices'][0]['id']}").json()
    assert device["addresses"][0]["ssid"] == "IoT"
