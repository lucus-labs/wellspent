import traceback
from datetime import date
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.features.setup import about_you, routes
from app.modules.auth.tests.test_auth import (
    ORIGIN,
    PREFIX,
    add_member,
    change_password,
    local_signin,
    new_client,
    session_headers,
    signin,
)
from app.modules.database import DatabaseError

SETUP = f"{PREFIX}/api/setup"
ROBIN = {"name": "Robin Example", "birth_date": "1985-04-12"}


@pytest.fixture
def admin(auth_env: Any, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    for module in (about_you, routes):
        monkeypatch.setattr(module, "today", lambda: date(2026, 3, 10))
    client: TestClient = auth_env[0]
    signin(client)
    return client


def change(client: TestClient, method: str, path: str, body: Any = None) -> Any:
    return client.request(
        method, f"{SETUP}{path}", headers=session_headers(client), json=body
    )


def test_setup_remembers_where_it_got_to(admin: TestClient) -> None:
    empty = {"name": None, "birth_date": None, "age": None}
    assert admin.get(SETUP).json() == {"step": "about_you", **empty}

    saved = change(admin, "PUT", "/about-you", ROBIN)
    assert saved.json() == {"step": "summary", **ROBIN, "age": 40}

    returning = new_client(admin.app)
    local_signin(returning, "admin")
    assert returning.get(SETUP).json() == saved.json()

    assert change(returning, "POST", "/finish").json()["step"] == "done"
    edited = change(returning, "PUT", "/about-you", {**ROBIN, "name": "Robin Sample"})
    assert edited.json() == {**saved.json(), "step": "done", "name": "Robin Sample"}


def test_skipping_moves_on_and_keeps_saved_answers(admin: TestClient) -> None:
    skipped = change(admin, "POST", "/about-you/skip").json()
    assert skipped == {
        "step": "summary",
        "name": None,
        "birth_date": None,
        "age": None,
    }
    saved = change(admin, "PUT", "/about-you", ROBIN).json()
    assert change(admin, "POST", "/about-you/skip").json() == saved


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        "Robin",
        {},
        {**ROBIN, "name": " "},
        {**ROBIN, "birth_date": "1985-02-30"},
        {**ROBIN, "birth_date": "2026-03-11"},
    ],
)
def test_bad_answers_get_a_message_and_change_nothing(
    admin: TestClient, body: Any
) -> None:
    saved = change(admin, "PUT", "/about-you", ROBIN).json()
    refused = change(admin, "PUT", "/about-you", body)
    assert refused.status_code == 422
    # The web app shows the message only if it's plain text.
    assert isinstance(refused.json()["detail"], str)
    assert admin.get(SETUP).json() == saved


def test_household_members_share_setup(admin: TestClient) -> None:
    add_member(admin)
    change(admin, "PUT", "/about-you", ROBIN)
    member = new_client(admin.app)
    local_signin(member, "member")
    assert member.get(SETUP).status_code == 403  # must choose a password first
    change_password(member, "another long passphrase for tests")
    local_signin(member, "member", "another long passphrase for tests")

    assert member.get(SETUP).json()["name"] == "Robin Example"
    change(member, "PUT", "/about-you", {**ROBIN, "name": "Robin Sample"})
    change(member, "POST", "/finish")
    seen = admin.get(SETUP).json()
    assert (seen["name"], seen["step"]) == ("Robin Sample", "done")


def test_other_households_are_kept_apart(admin: TestClient, auth_env: Any) -> None:
    _, database_url, _ = auth_env
    neighbour_household = uuid4()
    with psycopg.connect(database_url) as connection:
        # One install has one household today. Setup must not rely on that.
        for name in ("ck_household_singleton", "uq_household_singleton"):
            connection.execute(f"ALTER TABLE household DROP CONSTRAINT {name}")
        connection.execute(
            "INSERT INTO household (id, name) VALUES (%s, 'Neighbour')",
            (neighbour_household,),
        )
        connection.execute(
            """INSERT INTO app_user (id, username, password_hash, household_id)
               SELECT %s, 'neighbour', password_hash, %s FROM app_user""",
            (uuid4(), neighbour_household),
        )
    mine = change(admin, "PUT", "/about-you", ROBIN).json()
    neighbour = new_client(admin.app)
    local_signin(neighbour, "neighbour")

    assert neighbour.get(SETUP).json()["step"] == "about_you"
    change(neighbour, "POST", "/finish")
    change(neighbour, "POST", "/about-you/skip")
    assert neighbour.get(SETUP).json()["name"] is None
    theirs = {"name": "Kim Neighbour", "birth_date": "1990-01-02"}
    change(neighbour, "PUT", "/about-you", theirs)
    change(neighbour, "POST", "/finish")
    assert admin.get(SETUP).json() == mine


def test_changes_need_a_session_and_csrf_token(admin: TestClient) -> None:
    unprotected = admin.put(
        f"{SETUP}/about-you", headers={"Origin": ORIGIN}, json=ROBIN
    )
    assert unprotected.status_code == 403
    assert new_client(admin.app).get(SETUP).status_code == 401


def test_failed_save_is_logged_without_the_answers(
    admin: TestClient, auth_env: Any
) -> None:
    _, database_url, _ = auth_env
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "ALTER TABLE household_setup ADD CHECK (name <> 'Robin Example')"
        )
    # The test client raises the same error the server would log.
    with pytest.raises(DatabaseError) as failure:
        change(admin, "PUT", "/about-you", ROBIN)
    logged = "".join(traceback.format_exception(failure.value))
    assert "CheckViolation" in logged
    for private in ("Robin", "1985"):
        assert private not in logged
