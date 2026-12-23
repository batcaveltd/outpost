"""The site answers only on the home network (R62).

A request whose client address is outside the allowed networks gets 403 on every route
except `/healthz`, which the container health checks call. The client address is the TCP
peer, unless the peer is a trusted proxy (the `web` container), in which case it is the
right-most `X-Forwarded-For` entry that is not itself a trusted proxy.
"""

import json
from ipaddress import IPv4Address, IPv6Address, ip_address

from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import Network

type Address = IPv4Address | IPv6Address

OPEN_PATHS = frozenset({"/healthz"})


def _parse(value: str) -> Address | None:
    try:
        address = ip_address(value.strip())
    except ValueError:
        return None
    if isinstance(address, IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _within(address: Address, networks: list[Network]) -> bool:
    return any(address.version == net.version and address in net for net in networks)


def client_address(
    peer: str | None, forwarded_for: str | None, trusted_proxies: list[Network]
) -> Address | None:
    address = _parse(peer) if peer else None
    if address is None or not forwarded_for or not _within(address, trusted_proxies):
        return address
    for hop in reversed(forwarded_for.split(",")):
        hop_address = _parse(hop)
        if hop_address is None:
            return None
        if not _within(hop_address, trusted_proxies):
            return hop_address
    return address


class HomeNetworkOnly:
    def __init__(
        self, app: ASGIApp, allowed: list[Network], trusted_proxies: list[Network]
    ) -> None:
        self.app = app
        self.allowed = allowed
        self.trusted_proxies = trusted_proxies

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in OPEN_PATHS:
            await self.app(scope, receive, send)
            return
        peer = scope.get("client")
        forwarded = None
        for name, value in scope.get("headers", []):
            if name == b"x-forwarded-for":
                forwarded = value.decode("latin-1")
        address = client_address(peer[0] if peer else None, forwarded, self.trusted_proxies)
        if address is not None and _within(address, self.allowed):
            await self.app(scope, receive, send)
            return
        body = json.dumps({"detail": "This site answers only on the home network"}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 403,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
