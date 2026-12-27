"""Helpers for Discord tests: Discord's REST API stubbed at the HTTP boundary.

No test talks to Discord. `DiscordApi` answers the three calls the connection makes, and the
`discord` fixture points the routes at an `HttpDiscordClient` built on it.
"""

import json
from datetime import datetime

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.discord.bot import run_pass
from app.discord.client import API, HttpDiscordClient
from app.discord.models import DiscordConnection, DiscordMessage, DiscordUnreachablePeriod
from app.discord.outbox import deliver_next

# The monitor tests' fixtures and scripted checks, for the tests of what a check queues.
from tests.network.conftest import T0, Channel, channel, confirmed  # noqa: F401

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
        # Messages Outpost posted: (channel id, body), oldest first.
        self.posted: list[tuple[str, dict[str, object]]] = []
        # Answers to give the next create-message calls instead of posting, such as 429.
        self.post_answers: list[httpx.Response] = []
        # Messages Outpost edited: (channel id, message id, new body), oldest first.
        self.edited: list[tuple[str, str, dict[str, object]]] = []
        self.edit_answers: list[httpx.Response] = []
        # Ids of Outpost's messages someone deleted in Discord.
        self.deleted: set[str] = set()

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
            case ["channels", channel_id, "messages"] if request.method == "POST":
                if self.post_answers:
                    return self.post_answers.pop(0)
                if not any(c["id"] == channel_id for cs in self.channels.values() for c in cs):
                    return httpx.Response(404, json={"message": "Unknown Channel", "code": 10003})
                self.posted.append((channel_id, json.loads(request.content)))
                return httpx.Response(200, json={"id": f"9{len(self.posted):017d}"})
            case ["channels", channel_id, "messages", message_id] if request.method == "PATCH":
                if self.edit_answers:
                    return self.edit_answers.pop(0)
                if message_id in self.deleted:
                    return httpx.Response(404, json={"message": "Unknown Message", "code": 10008})
                self.edited.append((channel_id, message_id, json.loads(request.content)))
                return httpx.Response(200, json={"id": message_id})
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


def connect_in_db(db: Session, api: DiscordApi, at: datetime) -> DiscordConnection:
    """A finished connection to Home and #network linked to Chris, written directly."""
    row = DiscordConnection(
        bot_token=api.token,
        token_saved_at=at,
        server_id=HOME,
        server_name="Home",
        channel_id=NETWORK,
        channel_name="network",
        web_url=WEB_URL,
        account_id=str(CHRIS["id"]),
        account_name="Chris",
        connected_at=at,
    )
    db.add(row)
    db.flush()
    return row


def deliver(db: Session, api: DiscordApi, at: datetime) -> list[dict[str, object]]:
    """Post every pending row as the `discord` service would; returns what was posted."""
    before = len(api.posted)
    client = api.client
    while deliver_next(db, client, at):
        pass
    return [body for _, body in api.posted[before:]]


def service(
    db: Session, api: DiscordApi, at: datetime, waits: list[float] | None = None
) -> list[dict[str, object]]:
    """One pass of the `discord` service at `at`, each step in a savepoint of the test's
    transaction; returns what was posted. Waits asked for by a 429 are recorded, not slept."""
    db.flush()
    before = len(api.posted)
    sessions = sessionmaker(bind=db.connection(), join_transaction_mode="create_savepoint")
    recorded: list[float] = [] if waits is None else waits
    run_pass(sessions, api.client, lambda: at, recorded.append)
    db.expire_all()
    return [body for _, body in api.posted[before:]]


def open_periods(db: Session) -> list[DiscordUnreachablePeriod]:
    return list(
        db.scalars(
            select(DiscordUnreachablePeriod).where(DiscordUnreachablePeriod.ended_at.is_(None))
        )
    )


def outbox(db: Session) -> list[DiscordMessage]:
    db.flush()
    return list(db.scalars(select(DiscordMessage).order_by(DiscordMessage.id)))


def embed(body: dict[str, object]) -> dict[str, object]:
    embeds = body["embeds"]
    assert isinstance(embeds, list) and len(embeds) == 1
    return embeds[0]


def words(body: dict[str, object]) -> str:
    """Every text a message shows: the mention line, title, description, fields and note."""
    e = embed(body)
    parts = [str(body.get("content", "")), str(e.get("title", "")), str(e.get("description", ""))]
    for field in e.get("fields", []):
        parts += [field["name"], field["value"]]
    parts.append(str(e.get("footer", {}).get("text", "")))
    return "\n".join(parts)


def link(body: dict[str, object]) -> str:
    """The Open in Outpost link, which is always the last button (R13)."""
    [row] = body["components"]
    button = row["components"][-1]
    assert (button["label"], button["style"]) == ("Open in Outpost", 5)
    return button["url"]


def buttons(body: dict[str, object]) -> list[str]:
    """The labels of the message's buttons, Open in Outpost last."""
    [row] = body["components"]
    return [button["label"] for button in row["components"]]


def button_id(body: dict[str, object], label: str) -> str:
    [row] = body["components"]
    [found] = [b for b in row["components"] if b["label"] == label]
    return found["custom_id"]


INTERACTION_TOKEN = "interaction-token"


def interaction(
    message_id: str | None,
    custom_id: str,
    *,
    user: dict[str, object] = CHRIS,
    channel_id: str = NETWORK,
    kind: int = 3,
    components: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    """A decoded INTERACTION_CREATE: a button pressed (kind 3) or a form submitted (kind 5)
    on Outpost's message `message_id`, by `user` in a server channel."""
    data: dict[str, object] = {"custom_id": custom_id}
    if components is not None:
        data["components"] = components
    return {
        "id": "777000000000000001",
        "token": INTERACTION_TOKEN,
        "type": kind,
        "guild_id": HOME,
        "channel_id": channel_id,
        "member": {"user": user},
        "message": {"id": message_id},
        "data": data,
    }


def press(
    db: Session, body: dict[str, object], label: str, at: datetime, **options: object
) -> dict[str, object]:
    """Press the button labelled `label` on the posted message `body` (the latest posted row
    whose message carries that button) and return Outpost's answer."""
    from app.discord.interactions import handle

    row = posted_row_for(db, body)
    answer = handle(db, interaction(row.discord_message_id, button_id(body, label), **options), at)
    assert answer is not None
    db.flush()
    return answer


def posted_row_for(db: Session, body: dict[str, object]) -> DiscordMessage:
    """The outbox row a posted body came from: the posted alert row whose rendered buttons
    name the same alert."""
    alert_ids = {
        b["custom_id"].split(":")[2]
        for b in body["components"][0]["components"]
        if "custom_id" in b
    }
    [alert_id] = alert_ids
    return db.scalars(
        select(DiscordMessage)
        .where(DiscordMessage.status == "posted", DiscordMessage.kind == "alert")
        .where(DiscordMessage.alert_id == alert_id)
    ).one()


def updated(answer: dict[str, object]) -> dict[str, object]:
    """The message body an answer puts in place of the pressed message."""
    assert answer["type"] == 7, answer
    return answer["data"]


def private_text(answer: dict[str, object]) -> str:
    """The text of an answer only the presser sees."""
    assert answer["type"] == 4, answer
    assert answer["data"]["flags"] == 1 << 6
    return answer["data"]["content"]


def note(body: dict[str, object]) -> str:
    return str(embed(body).get("footer", {}).get("text", ""))


@pytest.fixture
def discord_on(
    channel: Channel,  # noqa: F811
    confirmed: Session,  # noqa: F811
    discord_api: DiscordApi,
) -> Channel:
    """A confirmed range, the ntfy stub, and Discord connected to #network with its defaults."""
    connect_in_db(confirmed, discord_api, T0)
    return channel


# --- Chat in the channel ---------------------------------------------------------------------

DIRECT = "511"
BOT = {"id": "611", "username": "outpost", "global_name": None, "bot": True}


def said(
    content: str,
    *,
    user: dict[str, object] = CHRIS,
    channel_id: str = NETWORK,
    guild_id: str | None = HOME,
    message_id: str = "880000000000000001",
) -> dict[str, object]:
    """A decoded MESSAGE_CREATE: `user` posted `content` in a channel (a server channel when
    `guild_id` is set, a direct message when it is None)."""
    message: dict[str, object] = {
        "id": message_id,
        "type": 0,
        "channel_id": channel_id,
        "author": user,
        "content": content,
    }
    if guild_id is not None:
        message["guild_id"] = guild_id
    return message


def chat_reply_row(db: Session) -> DiscordMessage:
    """The latest chat answer posted in the channel."""
    db.flush()
    return db.scalars(
        select(DiscordMessage)
        .where(DiscordMessage.kind == "chat_reply", DiscordMessage.status == "posted")
        .order_by(DiscordMessage.id.desc())
        .limit(1)
    ).one()


def all_buttons(body: dict[str, object]) -> list[dict[str, object]]:
    """Every button of a message, row after row."""
    return [b for row in body["components"] for b in row["components"]]


def labels(body: dict[str, object]) -> list[str]:
    return [str(b["label"]) for b in all_buttons(body)]


def press_chat(db: Session, body: dict[str, object], label: str, at: datetime) -> dict[str, object]:
    """Press the button labelled `label` on `body`, the latest chat answer posted in the
    channel, and return Outpost's answer."""
    from app.discord.interactions import handle

    row = chat_reply_row(db)
    [found] = [b for b in all_buttons(body) if b["label"] == label]
    answer = handle(db, interaction(row.discord_message_id, str(found["custom_id"])), at)
    assert answer is not None
    db.flush()
    return answer
