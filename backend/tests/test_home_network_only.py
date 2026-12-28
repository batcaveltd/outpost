from ipaddress import ip_address, ip_network

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from app.core.home_network import HomeNetworkOnly, client_address
from tests.conftest import PASSWORD, make_client

OUTSIDE = ("203.0.113.7", 50000)

ROUTES = [
    ("GET", "/api/v1/auth/state"),
    ("POST", "/api/v1/auth/password"),
    ("POST", "/api/v1/auth/sign-in"),
    ("POST", "/api/v1/auth/sign-out"),
    ("PUT", "/api/v1/auth/password"),
    ("GET", "/api/v1/network/settings"),
    ("PUT", "/api/v1/network/settings"),
    ("GET", "/api/v1/network/discord"),
    ("PUT", "/api/v1/network/discord/secret"),
    ("GET", "/api/v1/network/discord/servers/111/channels"),
    ("PUT", "/api/v1/network/discord/connection"),
    ("POST", "/api/v1/network/discord/link"),
    ("DELETE", "/api/v1/network/discord"),
    ("GET", "/docs"),
    ("GET", "/openapi.json"),
    ("GET", "/no-such-route"),
]


@pytest.fixture
def outside(db):
    from app.main import app

    yield make_client(db, client=OUTSIDE)
    app.dependency_overrides.clear()


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_an_outside_address_gets_403_on_every_route(outside, method, path):
    response = outside.request(method, path, json={"password": PASSWORD})
    assert response.status_code == 403
    assert response.json() == {"detail": "This site answers only on the home network"}


def test_an_outside_address_still_gets_healthz(outside):
    assert outside.get("/healthz").status_code == 200


def test_an_outside_address_cannot_set_the_first_password(outside, client):
    outside.post("/api/v1/auth/password", json={"password": PASSWORD})
    assert client.get("/api/v1/auth/state").json()["password_set"] is False


def test_a_home_address_reaches_the_api(client):
    assert client.get("/api/v1/auth/state").status_code == 200


def _guarded(trusted: str) -> TestClient:
    async def ok(_: object) -> PlainTextResponse:
        return PlainTextResponse("ok")

    app = Starlette(routes=[Route("/", ok)])
    guarded = HomeNetworkOnly(
        app, allowed=[ip_network("192.168.1.0/24")], trusted_proxies=[ip_network(trusted)]
    )
    return TestClient(guarded, client=("172.30.0.5", 40000))


def test_a_trusted_proxy_passes_on_the_home_client_address():
    client = _guarded("172.30.0.0/24")
    assert client.get("/", headers={"X-Forwarded-For": "192.168.1.9"}).status_code == 200
    assert client.get("/", headers={"X-Forwarded-For": "203.0.113.7"}).status_code == 403


def test_forwarded_for_from_an_untrusted_peer_is_ignored():
    client = _guarded("10.9.9.0/24")
    assert client.get("/", headers={"X-Forwarded-For": "192.168.1.9"}).status_code == 403


def test_a_spoofed_left_most_forwarded_entry_is_ignored():
    trusted = [ip_network("172.30.0.0/24")]
    address = client_address("172.30.0.5", "192.168.1.9, 203.0.113.7", trusted)
    assert address == ip_address("203.0.113.7")


def test_an_unparseable_peer_is_refused():
    assert client_address("testclient", None, []) is None


def test_an_ipv4_mapped_peer_is_read_as_ipv4():
    assert client_address("::ffff:192.168.1.9", None, []) == ip_address("192.168.1.9")
