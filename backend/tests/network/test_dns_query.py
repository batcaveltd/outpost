"""The two questions (PRD-0003 R12 to R14), asked of a scripted DNS server over real UDP."""

import socket
import struct
import threading
from collections.abc import Callable, Iterator
from ipaddress import IPv4Address

import pytest

from app.network import dns_query
from app.network.dns_query import DnsResult, ask, build_query, parse_reply, probe

type Answer = Callable[[bytes, str], bytes | None]


def name_in(query: bytes) -> str:
    labels, offset = [], 12
    while query[offset]:
        labels.append(query[offset + 1 : offset + 1 + query[offset]].decode())
        offset += 1 + query[offset]
    return ".".join(labels)


def reply(query: bytes, rcode: int = 0, address: str | None = None) -> bytes:
    header = query[:2] + struct.pack("!HHHHH", 0x8180 | rcode, 1, 1 if address else 0, 0, 0)
    body = query[12:]
    if address:
        body += b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 60, 4) + IPv4Address(address).packed
    return header + body


class Server:
    """Answers each query with `answer`, which returns None to stay silent."""

    def __init__(self) -> None:
        self.answer: Answer = lambda query, name: reply(query, 3)
        self.names: list[str] = []
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self) -> None:
        while True:
            try:
                query, client = self.sock.recvfrom(4096)
            except OSError:
                return
            if not query:
                return
            self.names.append(name_in(query))
            answer = self.answer(query, self.names[-1])
            if answer is not None and self.sock.fileno() != -1:
                self.sock.sendto(answer, client)


@pytest.fixture
def server(monkeypatch) -> Iterator[Server]:
    monkeypatch.setattr(dns_query, "TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(dns_query.ask, "__defaults__", (1, 1, 0.2, 53))
    running = Server()
    yield running
    running.sock.close()


def run(server: Server) -> DnsResult:
    return probe("127.0.0.1", "example.com", server.port)


def test_no_such_name_counts_as_working(server):
    result = run(server)

    assert result.server_ms is not None and result.internet_ms is not None


def test_every_check_asks_for_an_internet_name_never_asked_before(server):
    run(server)
    run(server)

    asked = [name for name in server.names if name.endswith(".example.com")]
    assert len(set(asked)) == 2
    assert all(name.startswith("outpost-check-") for name in asked)


@pytest.mark.parametrize("rcode", [2, 5])
def test_an_error_for_the_internet_name_is_a_failure_of_internet_names_only(server, rcode):
    server.answer = lambda query, name: reply(query, 3 if name == "localhost" else rcode)

    result = run(server)

    assert result.server_ms is not None and result.internet_ms is None


def test_silence_for_the_internet_name_is_a_failure_of_internet_names_only(server):
    server.answer = lambda query, name: reply(query, 3) if name == "localhost" else None

    result = run(server)

    assert result.server_ms is not None and result.internet_ms is None


def test_any_reply_about_itself_means_the_server_answers(server):
    """One that will not talk about localhost is asked about its version; refusing counts."""
    server.answer = lambda query, name: reply(query, 5) if name == "version.bind" else None

    result = run(server)

    assert result.server_ms is not None and result.internet_ms is None


def test_a_server_that_looks_names_up_is_answering_whatever_it_says_about_itself(server):
    server.answer = lambda query, name: reply(query, 3) if "example" in name else None

    result = run(server)

    assert result.server_ms is not None and result.internet_ms is not None


def test_a_silent_server_fails_both(server):
    server.answer = lambda query, name: None

    assert run(server) == DnsResult(None, None)


def test_a_closed_port_fails_both():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]

    assert probe("127.0.0.1", "example.com", port) == DnsResult(None, None)


def test_a_reply_to_another_query_is_ignored(server):
    server.answer = lambda query, name: b"\0\0" + reply(query, 0)[2:]

    assert ask("127.0.0.1", "example.com", port=server.port) is None


def test_the_addresses_in_a_reply_are_read(server):
    server.answer = lambda query, name: reply(query, 0, "192.0.2.7")

    found = ask("127.0.0.1", "ntfy.example", port=server.port)

    assert found is not None and found.addresses == (IPv4Address("192.0.2.7"),)


@pytest.mark.parametrize("cut", range(0, 45, 3))
def test_a_cut_off_reply_never_raises(cut):
    query = build_query(7, "ntfy.example")

    parse_reply(reply(query, 0, "192.0.2.7")[:cut], 7)
