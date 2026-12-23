from datetime import UTC, datetime

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import account_for_token
from app.db import get_session

SESSION_COOKIE = "outpost_session"


def session_token(request: Request) -> str | None:
    return request.cookies.get(SESSION_COOKIE)


def current_account(request: Request, session: Session = Depends(get_session)) -> Account:
    """Every versioned route except `auth/*` depends on this: no valid session, 401."""
    token = session_token(request)
    account = account_for_token(session, token, datetime.now(UTC)) if token else None
    if account is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in first")
    return account
