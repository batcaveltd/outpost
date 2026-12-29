"""Asking a DNS server a question over UDP, and reading the answer.

The DNS check asks two (PRD-0003 R12). Both are built so that the answer says one thing:

- `ask_server`: a question the server answers by itself. `localhost` never leaves a server
  that follows RFC 6761, and `version.bind` is about the server. Any reply counts (R14).
- `ask_internet`: a name that has never been looked up before, under a name on the internet.
  The server cannot have it in its cache, so an answer, even "no such name", came from the
  internet (R13). Pi-hole and others keep giving old answers after the internet is gone, so
  asking for a well-known name would hide the failure for up to an hour.
"""

import secrets
import socket
import struct
import time
from dataclasses import dataclass
from ipaddress import IPv4Address, ip_address

TIMEOUT_SECONDS = 2.0
TYPE_A = 1
TYPE_TXT = 16
CLASS_IN = 1
CLASS_CHAOS = 3
NOERROR = 0
NXDOMAIN = 3
# Seen in the DNS server's own log, so its owner can tell what is asking.
PROBE_PREFIX = "outpost-check"


@dataclass(frozen=True)
class Reply:
    rcode: int
    milliseconds: int
    addresses: tuple[IPv4Address, ...] = ()


def _encode(name: str) -> bytes:
    labels = [part.encode("idna") for part in name.rstrip(".").split(".")]
    return b"".join(bytes([len(label)]) + label for label in labels) + b"\0"


def build_query(query_id: int, name: str, qtype: int = TYPE_A, qclass: int = CLASS_IN) -> bytes:
    # One question, recursion wanted.
    header = struct.pack("!HHHHHH", query_id, 0x0100, 1, 0, 0, 0)
    return header + _encode(name) + struct.pack("!HH", qtype, qclass)


def _skip_name(message: bytes, offset: int) -> int:
    while True:
        length = message[offset]
        if length & 0xC0 == 0xC0:
            return offset + 2
        offset += 1 + length
        if length == 0:
            return offset


def parse_reply(message: bytes, query_id: int) -> tuple[int, tuple[IPv4Address, ...]] | None:
    """The reply's code and IPv4 addresses; None when it does not answer this query."""
    try:
        rid, flags, questions, answers, _, _ = struct.unpack("!HHHHHH", message[:12])
        if rid != query_id or not flags & 0x8000:
            return None
    except struct.error:
        return None
    found: list[IPv4Address] = []
    try:
        offset = 12
        for _ in range(questions):
            offset = _skip_name(message, offset) + 4
        for _ in range(answers):
            offset = _skip_name(message, offset)
            rtype, _, _, size = struct.unpack("!HHIH", message[offset : offset + 10])
            offset += 10
            if rtype == TYPE_A and size == 4:
                found.append(IPv4Address(message[offset : offset + 4]))
            offset += size
    except struct.error, IndexError, ValueError:
        # The code was readable; addresses in a cut-off reply are left out.
        pass
    return flags & 0x000F, tuple(found)


def ask(
    server: str,
    name: str,
    qtype: int = TYPE_A,
    qclass: int = CLASS_IN,
    timeout: float = TIMEOUT_SECONDS,
    port: int = 53,
) -> Reply | None:
    """Ask `server` once. None when it does not answer in `timeout` seconds."""
    query_id = secrets.randbits(16)
    family = socket.AF_INET6 if ip_address(server).version == 6 else socket.AF_INET
    started = time.monotonic()
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        try:
            # Connected, so only the server's own packets arrive and a closed port says so.
            sock.connect((server, port))
            sock.send(build_query(query_id, name, qtype, qclass))
            while (left := started + timeout - time.monotonic()) > 0:
                sock.settimeout(left)
                parsed = parse_reply(sock.recv(4096), query_id)
                if parsed is not None:
                    taken = max(1, round((time.monotonic() - started) * 1000))
                    return Reply(parsed[0], taken, parsed[1])
        except OSError:
            return None
    return None


def ask_server(server: str, port: int = 53) -> Reply | None:
    """Whether the server itself answers."""
    return ask(server, "localhost", port=port) or ask(
        server, "version.bind", TYPE_TXT, CLASS_CHAOS, port=port
    )


def ask_internet(server: str, internet_name: str, port: int = 53) -> Reply | None:
    """The reply to a name only the internet can answer for; None when it got none, or an
    error such as SERVFAIL."""
    name = f"{PROBE_PREFIX}-{secrets.token_hex(6)}.{internet_name}"
    reply = ask(server, name, port=port)
    return reply if reply is not None and reply.rcode in (NOERROR, NXDOMAIN) else None


@dataclass(frozen=True)
class DnsResult:
    """One check's two answers, in milliseconds; None for a question that failed."""

    server_ms: int | None
    internet_ms: int | None


def probe(server: str, internet_name: str, port: int = 53) -> DnsResult:
    itself = ask_server(server, port)
    internet = ask_internet(server, internet_name, port)
    # A server that looked a name up is answering, whatever it made of the first question.
    either = itself or internet
    return DnsResult(
        either.milliseconds if either is not None else None,
        internet.milliseconds if internet is not None else None,
    )
