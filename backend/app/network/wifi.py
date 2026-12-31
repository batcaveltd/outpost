"""Which WiFi network (SSID) each device is on, read from the home's UniFi controller.

ARP cannot see this. When UniFi is on in Settings (`app.network.integrations`), the monitor
signs in to the self-hosted controller with a local, read-only account and reads its list of
connected clients after each scan. Without it, nothing here runs and no WiFi network is
shown.

The controller only adds detail: a failed read is logged and leaves the check, the states
and the last known WiFi networks as they were.
"""

import logging
import time
from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Protocol
from urllib.parse import quote

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.network.checks import monitor_state
from app.network.models import Address
from app.network.scanner import ScanResult, normalize_mac

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 3.0
# After a failure, wait before trying again, so a wrong password is not sent every check
# (the controller blocks an account that keeps failing to sign in).
RETRY_SECONDS = 600.0
SSID_MAX = 32


class WifiError(Exception):
    """The controller could not be read. The message never holds the password."""


class WifiSource(Protocol):
    # Why the last read failed, in words for Settings; null when it worked.
    problem: str | None

    def read(self) -> Mapping[str, str] | None:
        """The SSID of each connected WiFi client by hardware address; None if not known."""
        ...


def parse_clients(body: object) -> dict[str, str]:
    """`{"data": [{"mac", "essid", "is_wired"}]}`. Wired clients and odd rows are skipped."""
    rows = body.get("data") if isinstance(body, dict) else None
    if not isinstance(rows, list):
        raise WifiError("the client list is not in the expected form")
    found: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("is_wired"):
            continue
        mac, ssid = row.get("mac"), row.get("essid")
        if not isinstance(mac, str) or not isinstance(ssid, str) or not ssid:
            continue
        try:
            found[normalize_mac(mac)] = ssid[:SSID_MAX]
        except ValueError:
            continue
    return found


class UnifiWifi:
    """A self-hosted UniFi Network application (not UniFi OS, whose paths differ)."""

    def __init__(
        self,
        client: httpx.Client,
        username: str,
        password: str,
        site: str = "default",
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.client = client
        self.username = username
        self.password = password
        self.path = f"/api/s/{quote(site, safe='')}/stat/sta"
        self.monotonic = monotonic
        self.signed_in = False
        self.retry_at: float | None = None
        self.problem: str | None = None

    def read(self) -> dict[str, str] | None:
        if self.retry_at is not None and self.monotonic() < self.retry_at:
            return None
        try:
            found = self._clients()
        except (WifiError, httpx.HTTPError, ValueError) as error:
            # Only a WifiError's text is known to hold nothing private.
            reason = str(error) if isinstance(error, WifiError) else type(error).__name__
            log.warning(
                "WiFi networks not read: %s; trying again in %d minutes",
                reason,
                RETRY_SECONDS // 60,
            )
            self.signed_in = False
            self.retry_at = self.monotonic() + RETRY_SECONDS
            self.problem = _plain(error)
            return None
        if self.retry_at is not None:
            log.info("WiFi networks read again")
            self.retry_at = None
        self.problem = None
        return found

    def _clients(self) -> dict[str, str]:
        fresh = not self.signed_in
        if fresh:
            self._sign_in()
        response = self.client.get(self.path)
        if response.status_code == 401 and not fresh:
            # The session ran out.
            self._sign_in()
            response = self.client.get(self.path)
        if response.status_code != 200:
            raise WifiError(f"the controller answered {response.status_code} to the client list")
        return parse_clients(response.json())

    def _sign_in(self) -> None:
        self.signed_in = False
        self.client.cookies.clear()
        response = self.client.post(
            "/api/login", json={"username": self.username, "password": self.password}
        )
        if response.status_code != 200:
            raise WifiError(f"the controller answered {response.status_code} to the sign-in")
        self.signed_in = True


def _plain(error: Exception) -> str:
    """Why a read failed, for the owner. An error's own text may name what is private."""
    if isinstance(error, WifiError):
        return str(error)
    if isinstance(error, httpx.ConnectError) and "CERTIFICATE" in str(error).upper():
        return "the controller's certificate could not be verified"
    if isinstance(error, httpx.TimeoutException):
        return "the controller took too long to answer"
    if isinstance(error, httpx.HTTPError):
        return "the controller could not be reached"
    return "the controller's answer could not be read"


def connect_unifi(
    url: str, username: str, password: str, site: str = "default", verify_tls: bool = True
) -> UnifiWifi:
    client = httpx.Client(base_url=url, verify=verify_tls, timeout=TIMEOUT_SECONDS)
    return UnifiWifi(client, username, password, site)


def record_wifi(
    session: Session, scan: ScanResult, networks: Mapping[str, str], now: datetime
) -> None:
    """Set the WiFi network of each address that answered this scan.

    One that answered but is not among the WiFi clients has none (it may be wired). One
    that did not answer keeps the network it was last on.
    """
    answered = {host.hardware_address for host in scan.hosts}
    if answered:
        for address in session.scalars(
            select(Address).where(Address.hardware_address.in_(answered))
        ):
            address.ssid = networks.get(address.hardware_address)
    monitor_state(session).wifi_read_at = now
    session.flush()
