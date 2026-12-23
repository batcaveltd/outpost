def test_healthz_reaches_the_database(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_healthz_is_503_when_the_database_cannot_be_queried(db):
    from sqlalchemy.exc import OperationalError

    from app.db import get_session
    from app.main import app
    from tests.conftest import make_client

    class Unreachable:
        def execute(self, *_: object) -> None:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    client = make_client(db)
    app.dependency_overrides[get_session] = lambda: Unreachable()
    try:
        assert client.get("/healthz").status_code == 503
    finally:
        app.dependency_overrides.clear()
