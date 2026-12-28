"""Settings come from the environment and nowhere else."""

from functools import lru_cache
from ipaddress import IPv4Network, IPv6Network, ip_network
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings

type Network = IPv4Network | IPv6Network

PRIVATE_NETWORKS = "127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,::1/128,fc00::/7"


def parse_networks(value: str) -> list[Network]:
    """Comma-separated CIDRs, e.g. `192.168.1.0/24,127.0.0.1/32`. Blank means none."""
    return [ip_network(part.strip(), strict=False) for part in value.split(",") if part.strip()]


class Settings(BaseSettings):
    app_name: str = "outpost"
    database_url: str
    # Clients outside these networks get 403 on every route but /healthz (R62).
    allowed_client_networks: str = PRIVATE_NETWORKS
    # Peers whose X-Forwarded-For is believed: the web container's proxy. Blank trusts nobody.
    trusted_proxy_networks: str = ""
    session_cookie_secure: bool = False
    session_days: int = 30
    # Development only: seeds the fixed dev password. Never set in production.
    dev_seed: bool = False
    # How the monitor finds devices: `arp` runs arp-scan (needs a Linux host and NET_RAW);
    # `fake` reads `fake_network_file`, for development where Docker cannot see the LAN.
    scanner: Literal["arp", "fake"] = "arp"
    fake_network_file: str = "dev/fake_network.json"
    # Where the monitor reads its own interface, range and gateway.
    route_table_file: str = "/proc/net/route"
    # The home's time zone (`TZ`), for the clock times written into alert text (R52).
    tz: str = "UTC"
    # The local model server chat calls (Ollama's HTTP API) and the model it asks. Nothing
    # chat sends leaves the machine (PLAN-0001 Q3).
    chat_model_url: str = "http://ollama:11434"
    chat_model: str = "qwen3:8b"
    # A CPU-only host can take a while to answer; longer than this is "unavailable".
    chat_timeout_seconds: float = 120.0
    # How Outpost reaches Discord: `http` calls Discord's API; `fake` answers as server Home,
    # channel network and account chris with the secret `outpost-dev`, for development.
    discord_client: Literal["http", "fake"] = "http"
    # The home's self-hosted UniFi controller, for the WiFi network each device is on. Only the
    # monitor reads it. Blank turns this off. Use a local account with the read-only role.
    unifi_url: str = ""
    unifi_username: str = ""
    unifi_password: SecretStr = SecretStr("")
    unifi_site: str = "default"
    # The controller's own certificate is self-signed. Set false only when it runs on this
    # same machine, where the traffic never crosses the network.
    unifi_verify_tls: bool = True

    @field_validator("tz")
    @classmethod
    def _known_zone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @field_validator("allowed_client_networks", "trusted_proxy_networks")
    @classmethod
    def _valid_networks(cls, value: str) -> str:
        parse_networks(value)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
