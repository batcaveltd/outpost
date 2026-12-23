"""AC5: ARP replies become hardware address, IP, maker and private flag; ARP alone is enough."""

import json
import struct
import subprocess
from ipaddress import IPv4Address, IPv4Network

import pytest

from app.network.checks import run_check
from app.network.scanner import (
    ArpScanner,
    FakeScanner,
    Host,
    is_private_address,
    normalize_mac,
    parse_arp_scan,
    parse_ptr_response,
    read_host_network,
)

from .conftest import at, device_for

HOME = IPv4Network("192.168.1.0/24")
GATEWAY = IPv4Address("192.168.1.1")

# `arp-scan --plain --ignoredups --format='${ip}\t${mac}\t${vendor}' 192.168.1.0/24`
ARP_SCAN_OUTPUT = (
    "192.168.1.1\t74:83:c2:10:00:01\tUbiquiti Inc\n"
    "192.168.1.42\t00:80:77:42:42:42\tBrother industries, LTD.\n"
    "192.168.1.97\tda:31:7b:02:c4:6e\t(Unknown: locally administered)\n"
    "192.168.1.112\t7C:9E:BD:55:01:3A\t(Unknown)\n"
)

# /proc/net/route on a host whose default route is 192.168.1.1 on eth0.
ROUTE_TABLE = (
    "Iface\tDestination\tGateway \tFlags\tRefCnt\tUse\tMetric\tMask\t\tMTU\tWindow\tIRTT\n"
    "eth0\t00000000\t0101A8C0\t0003\t0\t0\t100\t00000000\t0\t0\t0\n"
    "docker0\t000011AC\t00000000\t0001\t0\t0\t0\t0000FFFF\t0\t0\t0\n"
    "eth0\t0001A8C0\t00000000\t0001\t0\t0\t100\t00FFFFFF\t0\t0\t0\n"
)


def fixed(output: str):
    calls: list[list[str]] = []

    def run(argv):
        calls.append(list(argv))
        return output

    return run, calls


def test_arp_replies_become_hardware_address_ip_maker_and_private_flag():
    hosts = parse_arp_scan(ARP_SCAN_OUTPUT)

    assert [(h.hardware_address, str(h.ip_address), h.maker, h.is_private) for h in hosts] == [
        ("74:83:c2:10:00:01", "192.168.1.1", "Ubiquiti Inc", False),
        ("00:80:77:42:42:42", "192.168.1.42", "Brother industries, LTD.", False),
        ("da:31:7b:02:c4:6e", "192.168.1.97", None, True),
        ("7c:9e:bd:55:01:3a", "192.168.1.112", None, False),
    ]


def test_lines_that_are_not_replies_are_skipped():
    output = "Interface: eth0\n\nnot\ta reply\n192.168.1.5\t00:11:22:33:44:55\tAcme\n"
    assert [h.hardware_address for h in parse_arp_scan(output)] == ["00:11:22:33:44:55"]


@pytest.mark.parametrize(
    ("mac", "private"),
    [
        ("da:31:7b:02:c4:6e", True),
        ("02:00:00:00:00:01", True),
        ("A6:00:00:00:00:01", True),
        ("00:80:77:42:42:42", False),
        ("a4:cf:12:4f:2a:90", False),
    ],
)
def test_a_private_address_has_the_locally_administered_bit(mac, private):
    assert is_private_address(mac) is private


def test_hardware_addresses_are_normalised_and_checked():
    assert normalize_mac("A4-CF-12-4F-2A-90") == "a4:cf:12:4f:2a:90"
    with pytest.raises(ValueError):
        normalize_mac("a4:cf:12:4f:2a")


def test_the_scanner_runs_only_arp_scan_on_the_range():
    run, calls = fixed(ARP_SCAN_OUTPUT)
    scanner = ArpScanner("eth0", GATEWAY, run=run, resolve=lambda ip: None)

    scanner.scan(HOME)

    assert len(calls) == 1
    assert calls[0][0] == "arp-scan"
    assert calls[0][-1] == "192.168.1.0/24"
    assert "--interface=eth0" in calls[0]


def test_a_device_that_answers_arp_but_not_ping_counts_as_answering(confirmed):
    # The printer drops ping; it is in the scan because it answered ARP, and nothing pings it.
    run, _ = fixed(ARP_SCAN_OUTPUT)
    result = ArpScanner("eth0", GATEWAY, run=run, resolve=lambda ip: None).scan(HOME)
    assert result.gateway_answered
    assert "00:80:77:42:42:42" in {h.hardware_address for h in result.hosts}

    run_check(confirmed, result, at(0))

    printer = device_for(confirmed, "00:80:77:42:42:42")
    assert (printer.state, printer.last_seen_at) == ("online", at(0))


def test_the_router_not_answering_arp_means_the_router_was_not_reached():
    run, _ = fixed("192.168.1.42\t00:80:77:42:42:42\tBrother\n")
    result = ArpScanner("eth0", GATEWAY, run=run, resolve=lambda ip: None).scan(HOME)
    assert not result.gateway_answered


def test_a_failed_arp_scan_is_treated_as_the_router_not_answering():
    def fail(argv):
        raise subprocess.CalledProcessError(1, argv)

    result = ArpScanner("eth0", GATEWAY, run=fail, resolve=lambda ip: None).scan(HOME)
    assert (result.gateway_answered, result.hosts) == (False, [])


def test_the_reported_name_comes_from_the_resolver():
    run, _ = fixed(ARP_SCAN_OUTPUT)
    names = {IPv4Address("192.168.1.1"): "UDM-Pro"}
    result = ArpScanner("eth0", GATEWAY, run=run, resolve=names.get).scan(HOME)
    assert [h.reported_name for h in result.hosts] == ["UDM-Pro", None, None, None]


def test_the_range_found_comes_from_the_default_route():
    host = read_host_network(ROUTE_TABLE)
    assert host is not None
    assert (host.interface, host.network, host.gateway) == ("eth0", HOME, GATEWAY)


def test_no_default_route_finds_no_range():
    assert read_host_network(ROUTE_TABLE.splitlines()[0] + "\n") is None


def ptr_answer(query_id: int, name: str) -> bytes:
    def encode(text: str) -> bytes:
        return b"".join(bytes([len(p)]) + p.encode() for p in text.split(".")) + b"\0"

    question = encode("1.1.168.192.in-addr.arpa") + struct.pack("!HH", 12, 1)
    rdata = encode(name)
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 12, 1, 60, len(rdata)) + rdata
    return struct.pack("!HHHHHH", query_id, 0x8180, 1, 1, 0, 0) + question + answer


def test_a_reverse_dns_answer_gives_the_reported_name():
    assert parse_ptr_response(ptr_answer(7, "udm-pro.lan"), 7) == "udm-pro.lan"


def test_a_reverse_dns_answer_to_another_query_is_ignored():
    assert parse_ptr_response(ptr_answer(7, "udm-pro.lan"), 8) is None


def test_the_fake_scanner_reads_the_network_file(tmp_path):
    path = tmp_path / "network.json"
    devices = [
        {"hardware_address": "74:83:c2:10:00:01", "ip_address": "192.168.1.1", "maker": "U"},
        {"hardware_address": "00:80:77:42:42:42", "ip_address": "192.168.1.42", "answers": False},
        {"hardware_address": "00:11:22:33:44:55", "ip_address": "10.0.0.5"},
    ]
    path.write_text(json.dumps({"gateway": "192.168.1.1", "devices": devices}))

    result = FakeScanner(path).scan(HOME)

    assert result.gateway_answered
    assert result.hosts == [Host("74:83:c2:10:00:01", IPv4Address("192.168.1.1"), "U", None)]
