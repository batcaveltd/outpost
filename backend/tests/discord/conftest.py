"""Helpers for Discord tests: Discord's REST API stubbed at the HTTP boundary.

No test talks to Discord. `DiscordApi` answers the three calls the connection makes, and the
`discord` fixture points the routes at an `HttpDiscordClient` built on it.
"""

import httpx
import pytest

from app.discord.client import API, HttpDiscordClient

SECRET = "MTE5ODc2NTQzMjEw.Gx7abc.s3cret-bot-token-value"
OTHER_SECRET = "MTIwMDAwMDAwMDAw.Hy8def.replacement-bot-token"
WEB_URL = "http://192.168.1.10:8080"
HOME, CABIN = "111", "112"
NETWORK, GENERAL, VOICE, ALERTS = "211", "212", "213", "311"
CHRIS = {"id": "411", "username": "chris", "global_name": "Chris"}
SAM = {"id": "412", "username": "sam", "global_name": None}


class DiscordApi:
    """Discord, as the bot whose token is `token` sees it."""

    def __init__(self) -> None:
        self.token = SECRET
        self.guilds = [{"id": HOME, "name": "Home"}, {"id": CABIN, "name": "Cabin"}]
        self.channels: dict[str, list[dict[str, object]]] = {
            HOME: [
                {"id": NETWORK, "name": "network", "type": 0, "position": 2},
                {"id": GENERAL, "name": "general", "type": 0, "position": 1},
                {"id": VOICE, "name": "Lounge", "type": 2, "position": 0},
            ],
            CABIN: [{"id": ALERTS, "name": "alerts", "type": 0, "position": 0}],
        }
        self.messages: dict[str, list[dict[str, object]]] = {}
        self.reachable = True
        self.requests: list[httpx.Request] = []

    def post(self, channel_id: str, content: str, author: dict[str, object]) -> None:
        """A message in the channel, newest first as Discord lists them."""
        self.messages.setdefault(channel_id, []).insert(
            0, {"id": str(len(self.requests)), "content": content, "author": author}
        )

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if not self.reachable:
            raise httpx.ConnectError("Discord is down", request=request)
        if request.headers.get("Authorization") != f"Bot {self.token}":
            return httpx.Response(401, json={"message": "401: Unauthorized", "code": 0})
        parts = request.url.path.removeprefix("/api/v10/").split("/")
        match parts:
            case ["users", "@me", "guilds"]:
                return httpx.Response(200, json=self.guilds)
            case ["guilds", guild_id, "channels"] if guild_id in self.channels:
                return httpx.Response(200, json=self.channels[guild_id])
            case ["channels", channel_id, "messages"]:
                return httpx.Response(200, json=self.messages.get(channel_id, []))
        return httpx.Response(404, json={"message": "Unknown Guild", "code": 10004})

    @property
    def client(self) -> HttpDiscordClient:
        return HttpDiscordClient(
            httpx.Client(base_url=API, transport=httpx.MockTransport(self._handle))
        )


@pytest.fixture
def discord_api() -> DiscordApi:
    return DiscordApi()


@pytest.fixture
def discord(signed_in, discord_api: DiscordApi):
    """A signed-in client whose Discord routes call `discord_api`."""
    from app.discord.routes import get_discord_client
    from app.main import app

    app.dependency_overrides[get_discord_client] = lambda: discord_api.client
    yield signed_in
    app.dependency_overrides.pop(get_discord_client, None)


def choose(client, server_id: str = HOME, channel_id: str = NETWORK) -> dict[str, object]:
    response = client.put(
        "/api/v1/network/discord/connection",
        json={"server_id": server_id, "channel_id": channel_id, "web_url": WEB_URL},
    )
    assert response.status_code == 200, response.text
    return response.json()


def connect(client, api: DiscordApi, author: dict[str, object] = CHRIS) -> dict[str, object]:
    """All three steps: save the secret, choose Home and #network, post the code and Link."""
    assert client.put("/api/v1/network/discord/secret", json={"secret": api.token}).is_success
    code = choose(client)["link_code"]
    assert isinstance(code, str)
    api.post(NETWORK, f"here it is: {code}", author)
    response = client.post("/api/v1/network/discord/link")
    assert response.status_code == 200, response.text
    return response.json()
