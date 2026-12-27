"""The `discord` service: `python -m app.discord.bot`.

Every 2 seconds it posts the pending rows of the outbox (`app.discord.outbox`), oldest
first, each in its own transaction. When Discord asks it to wait (429) it waits that long
and tries the same row again; when Discord does not answer it leaves the row pending and
tries again on the next pass. Nothing is posted while Discord is not connected.

The compose health check reads a heartbeat file with `--healthcheck`.
"""

import logging
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import engine
from app.discord.client import (
    DiscordClient,
    DiscordRateLimited,
    DiscordUnreachable,
    default_client,
)
from app.discord.outbox import deliver_next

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


def deliver_pending(sessions: Sessions, client: DiscordClient, clock: Clock, sleep: Sleep) -> int:
    """One pass: post pending rows until none is left or Discord stops answering. Returns
    how many rows were handled."""
    handled = 0
    while True:
        try:
            with sessions() as session, session.begin():
                if not deliver_next(session, client, clock()):
                    return handled
            handled += 1
        except DiscordRateLimited as error:
            # The row's transaction rolled back, so it is still pending.
            log.info("Discord asked to wait %.1f seconds", error.retry_after)
            sleep(error.retry_after)
        except DiscordUnreachable as error:
            log.warning("Discord could not be reached; trying again shortly: %s", error)
            return handled


def run(heartbeat: Path = HEARTBEAT) -> None:
    logging.basicConfig(level=logging.INFO, format="discord: %(message)s")
    client = default_client()

    def sessions() -> Session:
        return Session(engine())

    log.info("started")
    while True:
        heartbeat.touch()
        try:
            deliver_pending(sessions, client, utc_now, time.sleep)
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
