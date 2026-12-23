"""The one account: first-start password, sign-in, sessions and password change (R66)."""

import hashlib
import secrets
from datetime import datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Account, AuthSession

_hasher = PasswordHasher()


class PasswordAlreadySet(Exception):
    pass


class NoPasswordSet(Exception):
    pass


class WrongPassword(Exception):
    pass


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def _verify(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError, InvalidHashError:
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def get_account(session: Session) -> Account | None:
    return session.scalars(select(Account)).one_or_none()


def _start_session(session: Session, account: Account, now: datetime, days: int) -> str:
    token = secrets.token_urlsafe(32)
    session.add(
        AuthSession(
            account_id=account.id,
            token_hash=_token_hash(token),
            created_at=now,
            expires_at=now + timedelta(days=days),
        )
    )
    session.flush()
    return token


def set_first_password(session: Session, password: str, now: datetime, days: int) -> str:
    """Create the account; only possible while none exists. Returns a session token."""
    if get_account(session) is not None:
        raise PasswordAlreadySet
    account = Account(password_hash=hash_password(password), created_at=now, updated_at=now)
    try:
        with session.begin_nested():
            session.add(account)
    except IntegrityError as error:  # another request created it first
        raise PasswordAlreadySet from error
    return _start_session(session, account, now, days)


def sign_in(session: Session, password: str, now: datetime, days: int) -> str:
    account = get_account(session)
    if account is None:
        raise NoPasswordSet
    if not _verify(account.password_hash, password):
        raise WrongPassword
    if _hasher.check_needs_rehash(account.password_hash):
        account.password_hash = hash_password(password)
    return _start_session(session, account, now, days)


def account_for_token(session: Session, token: str, now: datetime) -> Account | None:
    row = session.scalars(
        select(AuthSession).where(
            AuthSession.token_hash == _token_hash(token), AuthSession.expires_at > now
        )
    ).one_or_none()
    if row is None:
        return None
    return session.get(Account, row.account_id)


def sign_out(session: Session, token: str) -> None:
    session.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(token)))


def change_password(
    session: Session, account: Account, current: str, new: str, keep_token: str, now: datetime
) -> None:
    """Set a new password and end every other signed-in session."""
    if not _verify(account.password_hash, current):
        raise WrongPassword
    account.password_hash = hash_password(new)
    account.updated_at = now
    session.execute(
        delete(AuthSession).where(
            AuthSession.account_id == account.id,
            AuthSession.token_hash != _token_hash(keep_token),
        )
    )
