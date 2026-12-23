"""Chat routes: the history the panel polls, a question or command, and picking a device.

Questions and history answer 409 while chat is off, and a question answers 503 when the model
cannot be reached; every other route is unaffected (R50).
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.auth.deps import current_account
from app.chat.model import ChatModel, ModelUnavailable, get_chat_model
from app.chat.service import (
    PAGE,
    Ask,
    ChatOff,
    MessageList,
    MessageNotFound,
    Pick,
    PickInvalid,
    ask,
    list_messages,
    pick,
)
from app.db import get_session

router = APIRouter(prefix="/api/v1/chat", tags=["chat"], dependencies=[Depends(current_account)])

CHAT_OFF = "Chat is off. Turn it on in Settings."


@contextmanager
def chat_errors() -> Iterator[None]:
    try:
        yield
    except ChatOff as error:
        raise HTTPException(status.HTTP_409_CONFLICT, CHAT_OFF) from error
    except ModelUnavailable as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Chat is unavailable: the chat model could not be reached. Everything else works.",
        ) from error
    except MessageNotFound as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No such request") from error
    except PickInvalid as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error


@router.get("/messages")
def get_messages(
    limit: int = Query(PAGE, ge=1, le=PAGE), session: Session = Depends(get_session)
) -> MessageList:
    with chat_errors():
        return list_messages(session, limit)


@router.post("/messages")
def post_message(
    body: Ask,
    session: Session = Depends(get_session),
    model: ChatModel = Depends(get_chat_model),
) -> MessageList:
    with chat_errors():
        return ask(session, model, body.text, datetime.now(UTC))


@router.post("/messages/{message_id}/pick")
def post_pick(message_id: UUID, body: Pick, session: Session = Depends(get_session)) -> MessageList:
    with chat_errors():
        return pick(session, message_id, body.device_id, datetime.now(UTC))
