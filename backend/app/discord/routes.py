"""Discord connection routes (R1 to R3, R6), behind sign-in and the home-network guard (R8).

Each route calls one function in `connection.py`. Discord's answers map to: 422 when it
rejects a secret being saved, 409 when it rejects the saved one, 502 when it does not answer.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth.deps import current_account
from app.db import get_session
from app.discord.client import (
    DiscordClient,
    DiscordNotFound,
    DiscordRejected,
    DiscordUnreachable,
    default_client,
)
from app.discord.connection import (
    ChannelList,
    CodeNotFound,
    ConnectionBody,
    ConnectionInvalid,
    DiscordState,
    NoChannel,
    NoCode,
    NoSecret,
    SecretBody,
    SecretSaved,
    disconnect,
    link_account,
    list_channels,
    read_state,
    save_secret,
    set_connection,
    validate_secret,
)

router = APIRouter(
    prefix="/api/v1/network/discord",
    tags=["discord"],
    dependencies=[Depends(current_account)],
)


def get_discord_client() -> DiscordClient:
    """Discord itself, or the development fake; tests override this."""
    return default_client()


@contextmanager
def _discord_errors() -> Iterator[None]:
    """Map what Discord and the steps say about the saved secret to status codes."""
    try:
        yield
    except NoSecret as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "Save the connection secret first") from error
    except NoChannel as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "Choose the channel first") from error
    except NoCode as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "No code is waiting. Choose the channel again for a new one"
        ) from error
    except CodeNotFound as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    except ConnectionInvalid as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    except DiscordRejected as error:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Discord no longer accepts the saved secret. Replace it",
        ) from error
    except DiscordUnreachable as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Discord did not answer") from error


@router.get("")
def get_discord(session: Session = Depends(get_session)) -> DiscordState:
    return read_state(session)


@router.put("/secret")
def put_secret(
    body: SecretBody,
    session: Session = Depends(get_session),
    client: DiscordClient = Depends(get_discord_client),
) -> SecretSaved:
    try:
        secret = validate_secret(body.secret)
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(error)) from error
    try:
        return save_secret(session, client, secret, datetime.now(UTC))
    except DiscordRejected as error:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Discord did not accept this secret"
        ) from error
    except DiscordUnreachable as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Discord did not answer") from error


@router.get("/servers/{server_id}/channels")
def get_channels(
    server_id: str,
    session: Session = Depends(get_session),
    client: DiscordClient = Depends(get_discord_client),
) -> ChannelList:
    try:
        with _discord_errors():
            return list_channels(session, client, server_id)
    except DiscordNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The bot is not in that server") from error


@router.put("/connection")
def put_connection(
    body: ConnectionBody,
    session: Session = Depends(get_session),
    client: DiscordClient = Depends(get_discord_client),
) -> DiscordState:
    with _discord_errors():
        return set_connection(session, client, body)


@router.post("/link")
def post_link(
    session: Session = Depends(get_session),
    client: DiscordClient = Depends(get_discord_client),
) -> DiscordState:
    with _discord_errors():
        return link_account(session, client, datetime.now(UTC))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_discord(session: Session = Depends(get_session)) -> None:
    disconnect(session)
