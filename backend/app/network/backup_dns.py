"""Finding ntfy and Discord while the home's DNS is broken (PRD-0003 R27).

Alerts leave the house through services that have names, and the machine Outpost runs on may
look names up at the very server that failed. So the two services that send alerts, the
monitor and `discord`, wrap the process's name lookup: when a name on the internet cannot be
found, or DNS is known to be failing, it is asked for at the backup server set with the DNS
check. The connection is still checked against the service's own certificate, so a wrong
answer from there cannot receive an alert.

Nothing here does anything while the DNS check is off or its backup server is blank (R2).
"""

import logging
import socket
from dataclasses import dataclass
from ipaddress import ip_address
from typing import Any

from sqlalchemy.orm import Session

from app.network.dns_query import NOERROR, ask
from app.network.dns_state import dns_state
from app.network.integrations import dns_config
from app.network.models import DNS_FAILURES

log = logging.getLogger(__name__)

# Names that only mean something at home, never asked for outside it.
LOCAL_SUFFIXES = (".local", ".lan", ".home", ".internal", ".home.arpa", ".localdomain")

_original = socket.getaddrinfo


@dataclass(frozen=True)
class Backup:
    server: str
    # DNS is known to be failing: ask the backup before waiting for the usual lookup to fail.
    first: bool


_backup: Backup | None = None


def configure(backup: Backup | None) -> None:
    global _backup
    _backup = backup


def refresh(session: Session) -> None:
    """Take the backup server and the DNS check's state from the database."""
    config = dns_config(session)
    if config is None or config.backup_server is None:
        configure(None)
    else:
        failing = dns_state(session).state in DNS_FAILURES
        configure(Backup(config.backup_server, first=failing))


def _on_the_internet(host: object) -> str | None:
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if not isinstance(host, str):
        return None
    name = host.rstrip(".").lower()
    if "." not in name or name.endswith(LOCAL_SUFFIXES):
        return None
    try:
        ip_address(name)
    except ValueError:
        return name
    return None


def _ask_backup(backup: Backup, name: str, port: Any, rest: tuple[Any, ...]) -> list[Any]:
    if rest and rest[0] == socket.AF_INET6:
        return []
    reply = ask(backup.server, name)
    if reply is None or reply.rcode != NOERROR:
        return []
    found: list[Any] = []
    for address in reply.addresses:
        found += _original(str(address), port, *rest)
    if found:
        log.info("%s was found through the backup DNS server", name)
    return found


def getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):
    """`socket.getaddrinfo`, with the backup server."""
    rest = (family, type, proto, flags)
    backup, name = _backup, _on_the_internet(host)
    if backup is None or name is None:
        return _original(host, port, *rest)
    if backup.first and (found := _ask_backup(backup, name, port, rest)):
        return found
    try:
        return _original(host, port, *rest)
    except socket.gaierror:
        if not backup.first and (found := _ask_backup(backup, name, port, rest)):
            return found
        raise


def install() -> None:
    """Wrap this process's name lookup. Called once by a service that sends alerts."""
    socket.getaddrinfo = getaddrinfo
