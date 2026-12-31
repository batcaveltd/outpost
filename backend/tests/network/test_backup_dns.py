"""Finding the alert services while the home's DNS is broken (PRD-0003 R27)."""

import socket
from ipaddress import IPv4Address

import pytest

from app.network import backup_dns
from app.network.backup_dns import Backup
from app.network.dns_query import Reply
from app.network.integrations import DnsConfig, DnsSave, save_dns
from app.network.models import DnsState

from .conftest import at


@pytest.fixture
def lookups(monkeypatch):
    """The usual lookup and the backup, recording who was asked. The usual one fails for
    names unless `works` is set."""
    asked: list[tuple[str, str]] = []

    class Lookups:
        works = False
        calls = asked

    def usual(host, port, *rest):
        if host == "192.0.2.7":
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (host, port))]
        asked.append(("usual", host))
        if Lookups.works:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.0.2.1", port))]
        raise socket.gaierror("no answer")

    def ask(server, name):
        asked.append((server, name))
        return Reply(0, 5, (IPv4Address("192.0.2.7"),))

    monkeypatch.setattr(backup_dns, "_original", usual)
    monkeypatch.setattr(backup_dns, "ask", ask)
    yield Lookups
    backup_dns.configure(None)


def address(host="ntfy.example.com"):
    return backup_dns.getaddrinfo(host, 443)[0][4][0]


def test_without_a_backup_a_failed_lookup_fails(lookups):
    with pytest.raises(socket.gaierror):
        address()


def test_the_backup_is_asked_only_when_the_usual_lookup_fails(lookups):
    backup_dns.configure(Backup("1.1.1.1", first=False))
    lookups.works = True
    assert address() == "192.0.2.1"
    lookups.works = False
    assert address() == "192.0.2.7"
    assert lookups.calls[-1] == ("1.1.1.1", "ntfy.example.com")


def test_the_backup_is_asked_first_while_dns_is_failing(lookups):
    backup_dns.configure(Backup("1.1.1.1", first=True))

    assert address() == "192.0.2.7"
    assert lookups.calls == [("1.1.1.1", "ntfy.example.com")]


@pytest.mark.parametrize("host", ["db", "vault.local", "nas.home.arpa"])
def test_names_from_home_are_never_asked_outside_it(lookups, host):
    backup_dns.configure(Backup("1.1.1.1", first=True))

    with pytest.raises(socket.gaierror):
        address(host)
    assert lookups.calls == [("usual", host)]


def test_it_follows_the_settings_and_the_state(confirmed):
    db = confirmed
    backup_dns.refresh(db)
    assert backup_dns._backup is None

    save_dns(db, DnsSave(enabled=True, config=DnsConfig(server="192.168.1.53")), at(0))
    backup_dns.refresh(db)
    assert backup_dns._backup == Backup("1.1.1.1", first=False)

    db.query(DnsState).one().state = "not_answering"
    backup_dns.refresh(db)
    assert backup_dns._backup == Backup("1.1.1.1", first=True)

    blank = DnsConfig(server="192.168.1.53", backup_server="")
    save_dns(db, DnsSave(enabled=True, config=blank), at(60))
    backup_dns.refresh(db)
    assert backup_dns._backup is None
