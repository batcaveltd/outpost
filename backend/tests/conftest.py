"""Tests run against a real Postgres: a scratch `<database>_test` on the dev server.

The schema comes from the real migrations, so a test passes only if the migration does.
Each test runs inside one outer transaction that is rolled back at the end; the request's
own commit and rollback act on a savepoint inside it.
"""

import os
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

DEV_URL = make_url(os.environ["DATABASE_URL"])
TEST_DB = f"{DEV_URL.database}_test"

# Must happen before anything imports the app: settings are read once.
os.environ["DATABASE_URL"] = DEV_URL.set(database=TEST_DB).render_as_string(hide_password=False)
os.environ["DEV_SEED"] = "false"
# Alert text holds clock times; tests expect them in UTC whatever the stack's TZ is.
os.environ["TZ"] = "UTC"
os.environ.pop("ALLOWED_CLIENT_NETWORKS", None)
os.environ.pop("TRUSTED_PROXY_NETWORKS", None)

HOME_CLIENT = ("192.168.1.20", 50000)
PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    admin = create_engine(DEV_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)'))
        conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    yield
    from app.db import engine

    engine().dispose()
    with admin.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def db() -> Iterator[Session]:
    from app.db import engine

    connection = engine().connect()
    outer = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()


def make_client(db: Session, client: tuple[str, int] = HOME_CLIENT):
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app

    def session_in_test_transaction() -> Iterator[Session]:
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise

    app.dependency_overrides[get_session] = session_in_test_transaction
    return TestClient(app, client=client)


@pytest.fixture
def client(db: Session):
    from app.main import app

    yield make_client(db)
    app.dependency_overrides.clear()


@pytest.fixture
def use_model(signed_in):
    """Point the chat routes at a stub model (see `tests/chat/conftest.py`):
    `use_model(ScriptedModel(...))` installs it and returns it."""
    from app.chat.model import get_chat_model
    from app.main import app

    def install(stub):
        model = stub.model
        app.dependency_overrides[get_chat_model] = lambda: model
        return stub

    yield install
    app.dependency_overrides.pop(get_chat_model, None)


@pytest.fixture
def signed_in(client):
    """A client signed in to a freshly created account whose password is `PASSWORD`."""
    response = client.post("/api/v1/auth/password", json={"password": PASSWORD})
    assert response.status_code == 204
    return client
