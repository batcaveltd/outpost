from datetime import UTC, datetime

from sqlalchemy import select

from app.auth.models import Account
from app.auth.service import get_account
from app.dev_seed import DEV_PASSWORD, seed
from tests.conftest import PASSWORD


def test_first_start_reports_no_password_and_not_signed_in(client):
    assert client.get("/api/v1/auth/state").json() == {"password_set": False, "signed_in": False}


def test_setting_the_first_password_signs_in(client):
    response = client.post("/api/v1/auth/password", json={"password": PASSWORD})
    assert response.status_code == 204
    assert "outpost_session" in response.cookies
    assert client.get("/api/v1/auth/state").json() == {"password_set": True, "signed_in": True}
    assert client.get("/api/v1/network/settings").status_code == 200


def test_the_password_is_stored_only_as_an_argon2_hash(client, db):
    client.post("/api/v1/auth/password", json={"password": PASSWORD})
    account = db.scalars(select(Account)).one()
    assert account.password_hash.startswith("$argon2id$")
    assert PASSWORD not in account.password_hash


def test_the_first_password_can_be_set_only_once(signed_in):
    response = signed_in.post("/api/v1/auth/password", json={"password": "another password"})
    assert response.status_code == 409


def test_a_short_first_password_is_rejected(client):
    response = client.post("/api/v1/auth/password", json={"password": "short"})
    assert response.status_code == 422
    assert client.get("/api/v1/auth/state").json()["password_set"] is False


def test_signing_in_with_the_password_starts_a_session(signed_in):
    signed_in.post("/api/v1/auth/sign-out")
    signed_in.cookies.clear()
    assert signed_in.get("/api/v1/network/settings").status_code == 401

    response = signed_in.post("/api/v1/auth/sign-in", json={"password": PASSWORD})
    assert response.status_code == 204
    assert signed_in.get("/api/v1/network/settings").status_code == 200


def test_signing_in_with_a_wrong_password_is_401(signed_in):
    signed_in.cookies.clear()
    response = signed_in.post("/api/v1/auth/sign-in", json={"password": "not the password"})
    assert response.status_code == 401
    assert signed_in.get("/api/v1/network/settings").status_code == 401


def test_signing_in_before_a_password_is_set_is_409(client):
    response = client.post("/api/v1/auth/sign-in", json={"password": PASSWORD})
    assert response.status_code == 409


def test_signing_out_ends_the_session(signed_in):
    token = signed_in.cookies["outpost_session"]
    assert signed_in.post("/api/v1/auth/sign-out").status_code == 204
    signed_in.cookies.set("outpost_session", token)
    assert signed_in.get("/api/v1/network/settings").status_code == 401


def test_a_versioned_route_without_a_session_is_401(client):
    assert client.get("/api/v1/network/settings").status_code == 401
    assert client.put("/api/v1/network/settings", json={}).status_code == 401
    assert client.put("/api/v1/auth/password", json={}).status_code == 401


def test_a_made_up_session_token_is_401(client):
    client.post("/api/v1/auth/password", json={"password": PASSWORD})
    client.cookies.set("outpost_session", "made-up")
    assert client.get("/api/v1/network/settings").status_code == 401


def test_changing_the_password_from_settings(signed_in):
    response = signed_in.put(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "a brand new password"},
    )
    assert response.status_code == 204
    assert signed_in.get("/api/v1/network/settings").status_code == 200

    signed_in.cookies.clear()
    old = signed_in.post("/api/v1/auth/sign-in", json={"password": PASSWORD})
    assert old.status_code == 401
    new = signed_in.post("/api/v1/auth/sign-in", json={"password": "a brand new password"})
    assert new.status_code == 204


def test_changing_the_password_ends_other_sessions(signed_in, db):
    from tests.conftest import make_client

    other = make_client(db)
    assert other.post("/api/v1/auth/sign-in", json={"password": PASSWORD}).status_code == 204

    signed_in.put(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "a brand new password"},
    )
    assert other.get("/api/v1/network/settings").status_code == 401
    assert signed_in.get("/api/v1/network/settings").status_code == 200


def test_changing_the_password_with_a_wrong_current_password_is_403(signed_in):
    response = signed_in.put(
        "/api/v1/auth/password",
        json={"current_password": "not the password", "new_password": "a brand new password"},
    )
    assert response.status_code == 403
    signed_in.cookies.clear()
    assert signed_in.post("/api/v1/auth/sign-in", json={"password": PASSWORD}).status_code == 204


def test_a_short_new_password_is_rejected(signed_in):
    response = signed_in.put(
        "/api/v1/auth/password", json={"current_password": PASSWORD, "new_password": "short"}
    )
    assert response.status_code == 422


def test_the_dev_seed_sets_the_dev_password_once(db, client):
    now = datetime(2026, 12, 23, tzinfo=UTC)
    assert seed(db, now) is True
    assert seed(db, now) is False
    db.flush()
    assert len(db.scalars(select(Account)).all()) == 1
    assert client.post("/api/v1/auth/sign-in", json={"password": DEV_PASSWORD}).status_code == 204


def test_the_dev_seed_leaves_an_existing_password_alone(signed_in, db):
    before = get_account(db)
    assert before is not None
    hash_before = before.password_hash
    assert seed(db, datetime(2026, 12, 23, tzinfo=UTC)) is False
    assert get_account(db).password_hash == hash_before
