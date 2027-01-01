"""The router's own figures over SNMP version 2c (PRD-0007 R4, R9), read with net-snmp's tools.

Traffic comes from the 64-bit counters: the 32-bit ones roll over every 34 seconds at 1 Gbps.
The community goes to the tools in a private file, never on the command line, where anyone on
the machine could read it."""

import re
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

TIMEOUT_SECONDS = 15
# What can stand in the file without being read as something else.
COMMUNITY = re.compile(r"[^\s\"'\\#\x00-\x1f\x7f]+")

PORT_NAMES = ".1.3.6.1.2.1.31.1.1.1.1"
# The machine's uptime, and that of its SNMP service for a router that lacks the first.
UPTIMES = (".1.3.6.1.2.1.25.1.1.0", ".1.3.6.1.2.1.1.3.0")
RECEIVED, SENT = ".1.3.6.1.2.1.31.1.1.1.6", ".1.3.6.1.2.1.31.1.1.1.10"
ERRORS = (".1.3.6.1.2.1.2.2.1.14", ".1.3.6.1.2.1.2.2.1.20")


class SnmpError(Exception):
    """The router could not be read. The message never holds the community."""


@dataclass(frozen=True)
class RouterRead:
    uptime_seconds: float | None
    # Bytes since the router started.
    received: int
    sent: int
    errors: int


# Called with the command and the folder that holds its settings file.
type Run = Callable[[Sequence[str], str], subprocess.CompletedProcess[str]]


def _run(argv: Sequence[str], folder: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        list(argv),
        capture_output=True,
        text=True,
        timeout=TIMEOUT_SECONDS,
        env={
            "LC_ALL": "C",
            "PATH": "/usr/local/bin:/usr/bin:/bin",
            "SNMPCONFPATH": folder,
            "SNMP_PERSISTENT_DIR": folder,
            "MIBS": "",
        },
    )


def _ask(run: Run, folder: str, tool: str, address: str, oids: Sequence[str]) -> dict[str, str]:
    where = f"udp6:[{address}]" if ":" in address else address
    try:
        done = run([tool, "-v2c", "-r1", "-t3", "-OqntUe", where, *oids], folder)
    except (OSError, subprocess.SubprocessError) as error:
        raise SnmpError("The router could not be asked") from error
    if done.returncode != 0:
        if "Timeout" in done.stderr:
            raise SnmpError("The router did not answer. Check its address and the community")
        raise SnmpError("The router could not be read over SNMP")
    found = {}
    for line in done.stdout.splitlines():
        oid, _, value = line.partition(" ")
        if oid.startswith(".") and not value.startswith("No "):
            found[oid] = value.strip().strip('"')
    return found


def read_router(address: str, community: str, port: str, run: Run = _run) -> RouterRead:
    if not COMMUNITY.fullmatch(community):
        raise SnmpError("The community cannot be used")
    with tempfile.TemporaryDirectory(prefix="snmp-") as folder:
        settings = Path(folder, "snmp.conf")
        settings.touch(mode=0o600)
        settings.write_text(f"defCommunity {community}\n")
        names = _ask(run, folder, "snmpwalk", address, [PORT_NAMES])
        index = next((oid.rpartition(".")[2] for oid, n in names.items() if n == port), None)
        if index is None:
            known = ", ".join(list(names.values())[:12]) or "none"
            raise SnmpError(f"The router has no port named {port}. Its ports: {known}")
        oids = [f"{oid}.{index}" for oid in (RECEIVED, SENT, *ERRORS)]
        found = _ask(run, folder, "snmpget", address, [*UPTIMES, *oids])
    try:
        received, sent = (int(found[oid]) for oid in oids[:2])
        errors = sum(int(found.get(oid, 0)) for oid in oids[2:])
        ticks = next((int(found[oid]) for oid in UPTIMES if oid in found), None)
    except KeyError as error:
        raise SnmpError(f"The router has no 64-bit counters for {port}") from error
    except ValueError as error:
        raise SnmpError("The router's answer was not understood") from error
    return RouterRead(None if ticks is None else ticks / 100, received, sent, errors)
