"""The `discord` service: `python -m app.discord.bot`.

Every 2 seconds it makes one pass (`run_pass`):

1. While an unreachable period is open (`app.discord.unreachable`), it probes Discord and
   stops there until Discord answers; the answer queues the catch-up.
2. It posts the pending rows of the outbox (`app.discord.outbox`), oldest first.
3. It makes the pending edits of posted messages (R19), oldest first.

Each row is handled in its own transaction. When Discord asks it to wait (429) it waits that
long and tries the same row again (it does not drop it). When Discord does not answer it
opens an unreachable period, which holds what waits. Nothing is posted while Discord is not
connected.

Beside the loop, a thread keeps the Gateway open (`app.discord.gateway`) and hands each
button press to `app.discord.interactions` (PLAN-0002 work order D), and each message in the
channel to `app.discord.channel_chat` on a worker thread (work order E).

The compose health check reads a heartbeat file with `--healthcheck`.
"""

import logging
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.chat.model import default_model
from app.config import get_settings
from app.db import engine
from app.discord import gateway, unreachable
from app.discord.client import (
    DiscordClient,
    DiscordRateLimited,
    DiscordUnreachable,
    default_client,
)
from app.discord.interactions import dispatcher
from app.discord.outbox import connected, deliver_next, edit_next
from app.network import backup_dns

log = logging.getLogger("app.discord.bot")

HEARTBEAT = Path("/tmp/outpost-discord-heartbeat")
POLL_SECONDS = 2
STALE_SECONDS = 30

type Clock = Callable[[], datetime]
type Sleep = Callable[[float], None]
type Sessions = Callable[[], Session]


def is_alive(heartbeat: Path, now: float, stale_after: float = STALE_SECONDS) -> bool:
    try:
        return now - heartbeat.stat().st_mtime < stale_after
    except FileNotFoundError:
        return False


def utc_now() -> datetime:
    return datetime.now(UTC)


type Step = Callable[[Session, DiscordClient, datetime], bool]


def _drain(
    step: Step, sessions: Sessions, client: DiscordClient, clock: Clock, sleep: Sleep
) -> int:
    """Run `step` until it has nothing left or Discord stops answering. Returns how many
    rows it handled."""
    handled = 0
    while True:
        try:
            with sessions() as session, session.begin():
                if not step(session, client, clock()):
                    return handled
            handled += 1
        except DiscordRateLimited as error:
            # The row's transaction rolled back, so it is still waiting.
            log.info("Discord asked to wait %.1f seconds", error.retry_after)
            sleep(error.retry_after)
        except DiscordUnreachable as error:
            log.warning("Discord could not be reached: %s", error)
            with sessions() as session, session.begin():
                unreachable.start(session, clock())
            return handled


def deliver_pending(sessions: Sessions, client: DiscordClient, clock: Clock, sleep: Sleep) -> int:
    """Post pending rows until none is left or Discord stops answering."""
    return _drain(deliver_next, sessions, client, clock, sleep)


def edit_pending(sessions: Sessions, client: DiscordClient, clock: Clock, sleep: Sleep) -> int:
    """Make pending edits until none is left or Discord stops answering."""
    return _drain(edit_next, sessions, client, clock, sleep)


def run_pass(sessions: Sessions, client: DiscordClient, clock: Clock, sleep: Sleep) -> None:
    with sessions() as session, session.begin():
        if not unreachable.check(session, client, clock()):
            return
    deliver_pending(sessions, client, clock, sleep)
    with sessions() as session:
        if unreachable.unreachable_since(session) is not None:
            return
    edit_pending(sessions, client, clock, sleep)


def gateway_token(sessions: Sessions) -> str | None:
    """The secret to open the Gateway with: set once Discord is connected, else None. The
    fake client has no Gateway, so with it this is always None."""
    if get_settings().discord_client == "fake":
        return None
    try:
        with sessions() as session:
            connection = connected(session)
            return connection.bot_token if connection is not None else None
    except SQLAlchemyError:
        return None


def start_gateway(sessions: Sessions, client: DiscordClient) -> threading.Thread:
    """Read button presses and channel messages on the Gateway in a thread beside the
    delivery loop (R23 to R30, R32). Messages are answered one at a time on a worker of
    their own, so a slow model does not stop the Gateway's heartbeat."""
    chat = ThreadPoolExecutor(max_workers=1, thread_name_prefix="discord-chat")
    thread = threading.Thread(
        target=gateway.run,
        args=(
            lambda: gateway_token(sessions),
            dispatcher(sessions, client, utc_now, model=default_model, later=chat.submit),
        ),
        name="discord-gateway",
        daemon=True,
    )
    thread.start()
    return thread


def run(heartbeat: Path = HEARTBEAT) -> None:
    logging.basicConfig(level=logging.INFO, format="discord: %(message)s")
    client = default_client()

    def sessions() -> Session:
        return Session(engine())

    backup_dns.install()
    start_gateway(sessions, client)
    log.info("started")
    while True:
        heartbeat.touch()
        try:
            with sessions() as session, session.begin():
                backup_dns.refresh(session)
            run_pass(sessions, client, utc_now, time.sleep)
        except SQLAlchemyError as error:
            # The api applies migrations on start; until it has, the table may not exist.
            log.warning("outbox not read: %s", type(error).__name__)
        time.sleep(POLL_SECONDS)


def main(argv: list[str]) -> int:
    if "--healthcheck" in argv:
        return 0 if is_alive(HEARTBEAT, time.time()) else 1
    run()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
