"""Development fixtures, loaded on `api` start when `DEV_SEED=true` (set in compose.yaml only).

Idempotent: running it again changes nothing. `outpost-dev` is a dev fixture, not a secret.
"""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.auth.models import Account
from app.auth.service import get_account, hash_password
from app.config import get_settings
from app.db import engine

DEV_PASSWORD = "outpost-dev"


def seed(session: Session, now: datetime) -> bool:
    """Set the dev password if no account exists. Returns whether anything was written."""
    if get_account(session) is not None:
        return False
    session.add(Account(password_hash=hash_password(DEV_PASSWORD), created_at=now, updated_at=now))
    return True


def main() -> None:
    if not get_settings().dev_seed:
        return
    with Session(engine()) as session, session.begin():
        if seed(session, datetime.now(UTC)):
            print(f"dev seed: password set to {DEV_PASSWORD!r}", flush=True)


if __name__ == "__main__":
    main()
