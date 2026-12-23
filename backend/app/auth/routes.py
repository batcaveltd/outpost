from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth import service
from app.auth.deps import SESSION_COOKIE, current_account, session_token
from app.auth.models import Account
from app.config import get_settings
from app.db import get_session

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

Password = Field(min_length=8, max_length=1024)


class AuthState(BaseModel):
    password_set: bool
    signed_in: bool


class NewPassword(BaseModel):
    password: str = Password


class SignIn(BaseModel):
    password: str = Field(min_length=1, max_length=1024)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Password


def _set_cookie(response: Response, token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=settings.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
        path="/",
    )


@router.get("/state")
def state(request: Request, session: Session = Depends(get_session)) -> AuthState:
    token = session_token(request)
    signed_in = (
        token is not None
        and service.account_for_token(session, token, datetime.now(UTC)) is not None
    )
    return AuthState(password_set=service.get_account(session) is not None, signed_in=signed_in)


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
def set_first_password(
    body: NewPassword, response: Response, session: Session = Depends(get_session)
) -> None:
    try:
        token = service.set_first_password(
            session, body.password, datetime.now(UTC), get_settings().session_days
        )
    except service.PasswordAlreadySet as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "The password is already set") from error
    _set_cookie(response, token)


@router.post("/sign-in", status_code=status.HTTP_204_NO_CONTENT)
def sign_in(body: SignIn, response: Response, session: Session = Depends(get_session)) -> None:
    try:
        token = service.sign_in(
            session, body.password, datetime.now(UTC), get_settings().session_days
        )
    except service.NoPasswordSet as error:
        raise HTTPException(status.HTTP_409_CONFLICT, "Set a password first") from error
    except service.WrongPassword as error:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong password") from error
    _set_cookie(response, token)


@router.post("/sign-out", status_code=status.HTTP_204_NO_CONTENT)
def sign_out(request: Request, response: Response, session: Session = Depends(get_session)) -> None:
    token = session_token(request)
    if token:
        service.sign_out(session, token)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.put("/password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    body: PasswordChange,
    request: Request,
    account: Account = Depends(current_account),
    session: Session = Depends(get_session),
) -> None:
    token = session_token(request) or ""
    try:
        service.change_password(
            session, account, body.current_password, body.new_password, token, datetime.now(UTC)
        )
    except service.WrongPassword as error:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "The current password is wrong") from error
