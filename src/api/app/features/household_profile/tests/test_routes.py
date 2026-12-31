"""Save and read the household profile through the API.

Test names start with the criterion they cover, from the household profile story.
"""

import json
import traceback
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from threading import Barrier
from time import monotonic, sleep
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.features.household_profile.routes import SAVE
from app.main import create_app
from app.modules.auth.security import hash_password
from app.modules.auth.tests.test_auth import (
    ORIGIN,
    PASSWORD,
    PREFIX,
    ROOT,
    add_member,
    change_password,
    local_signin,
    new_client,
    query,
    session_headers,
    signin,
)
from app.modules.database import DatabaseError

PROFILE = f"{PREFIX}/api/household-profile"
ALEX = {"name": "Alex Example", "birth_date": "1985-06-15"}
SAM = {"name": "Sam Sample", "birth_date": "1992-11-03"}
NOTHING = {"name": None, "birth_date": None, "age": None, "second_adult": None}
SAVED_ALEX = {**ALEX, "age": 42, "second_adult": None}
SAVED_SAM = {**SAM, "age": 34, "second_adult": None}
PRIVATE = ("Alex", "Example", "1985", "Sam", "Sample", "1992")
# The API refuses these for either adult.
UNREAL_BIRTH_DATES = [
    "2027-02-30",
    "2027-02-29",
    "1992-13-01",
    "1992-11-00",
    "92-11-03",
    "١٩٩٢-١١-٠٣",
    19921103,
]
REFUSED_BODIES = [
    (b'{"name": "Sam Sample", "birth_date": "1992-02-30"}', "birth_date_not_real"),
    (
        b'{"name": "Sam Sample", "birth_date": "2992-11-03"}',
        "birth_date_in_future",
    ),
    (
        json.dumps({**SAM, "name": "Sam Sample" * 11}).encode(),
        "name_too_long",
    ),
    (
        b'{"name": "Sam\\u0000Sample", "birth_date": "1992-11-03"}',
        "name_not_accepted",
    ),
    (
        b'{"name": "Sam Sample\\ud83d", "birth_date": "1992-11-03"}',
        "name_not_accepted",
    ),
    (b'{"name": "Sam Sample"}', "invalid_request"),
    (b'{"name": ["Sam Sample"], "birth_date": "1992-11-03"}', "invalid_request"),
    (b'{"name": "Sam Sample", "birth_date": "1992-11-03",', "invalid_request"),
    (b'{"name": "Sam\xff", "birth_date": "1992-11-03"}', "invalid_request"),
    (b"Sam Sample 1992-11-03", "invalid_request"),
    (b'{"Sam Sample 1992":' * 100_000, "invalid_request"),
]

pytestmark = pytest.mark.usefixtures("clock")


@pytest.fixture
def failing_saves(admin: TestClient, database_url_in_use: str) -> Iterator[None]:
    """Make PostgreSQL refuse Sam's details, with an error that holds the whole row."""
    query(
        database_url_in_use,
        "ALTER TABLE household_profile ADD CHECK (name <> 'Sam Sample')",
    )
    yield


def save(client: TestClient, body: Any) -> Any:
    return client.put(PROFILE, headers=session_headers(client), json=body)


def saved_rows(database_url: str) -> list[dict[str, Any]]:
    return query(database_url, "SELECT name, birth_date FROM household_profile")


def as_row(sent: dict[str, str]) -> dict[str, Any]:
    return {**sent, "birth_date": date.fromisoformat(sent["birth_date"])}


def neighbour_in_another_household(admin: TestClient, database_url: str) -> TestClient:
    """Sign in to a second household, made for this test."""
    household = uuid4()
    with psycopg.connect(database_url) as connection:
        # One install has one household today. The profile must not rely on that.
        for name in ("ck_household_singleton", "uq_household_singleton"):
            connection.execute(f"ALTER TABLE household DROP CONSTRAINT {name}")
        connection.execute(
            "INSERT INTO household (id, name) VALUES (%s, 'Neighbour')",
            (household,),
        )
        connection.execute(
            """INSERT INTO app_user (id, username, password_hash, household_id)
               SELECT %s, 'neighbour', password_hash, %s FROM app_user""",
            (uuid4(), household),
        )
    neighbour = new_client(admin.app)
    assert local_signin(neighbour, "neighbour").status_code == 200
    return neighbour


def holds_private_details(text: str) -> bool:
    return any(private in text for private in PRIVATE)


# Saving and reading


@pytest.mark.parametrize(
    ("sent", "answer"),
    [
        ({**ALEX, "name": None}, {**SAVED_ALEX, "name": None}),
        ({**ALEX, "birth_date": None}, {**NOTHING, "name": "Alex Example"}),
        ({"name": None, "birth_date": None}, NOTHING),
        (ALEX, SAVED_ALEX),
    ],
)
def test_f3_f18_either_detail_can_be_blank(
    admin: TestClient, sent: dict[str, Any], answer: dict[str, Any]
) -> None:
    assert admin.get(PROFILE).json() == NOTHING
    saved = save(admin, sent)
    assert saved.status_code == 200
    assert saved.json() == answer
    assert admin.get(PROFILE).json() == saved.json()


def test_f4_details_are_the_same_after_signing_out_and_in(admin: TestClient) -> None:
    saved = save(admin, ALEX).json()
    signed_out = admin.post(f"{PREFIX}/api/auth/logout", headers=session_headers(admin))
    assert signed_out.status_code == 200
    assert admin.get(PROFILE).status_code == 401
    signin(admin)
    assert admin.get(PROFILE).json() == saved == SAVED_ALEX


def test_f5_household_members_share_the_profile(admin: TestClient) -> None:
    add_member(admin)
    save(admin, ALEX)
    member = new_client(admin.app)
    local_signin(member, "member")
    assert member.get(PROFILE).status_code == 403  # must choose a password first
    change_password(member, "another long passphrase for tests")
    local_signin(member, "member", "another long passphrase for tests")

    assert member.get(PROFILE).json() == SAVED_ALEX
    assert save(member, SAM).status_code == 200
    assert admin.get(PROFILE).json() == SAVED_SAM


def test_f5_other_households_are_kept_apart(
    admin: TestClient, database_url_in_use: str
) -> None:
    mine = save(admin, ALEX).json()
    neighbour = neighbour_in_another_household(admin, database_url_in_use)

    assert neighbour.get(PROFILE).json() == NOTHING
    theirs = save(neighbour, SAM).json()
    assert neighbour.get(PROFILE).json() == theirs == SAVED_SAM
    assert admin.get(PROFILE).json() == mine


@pytest.mark.parametrize("blank", ["   ", "\u00a0\u00a0", "\t\t"])
def test_f7_name_of_only_spaces_is_saved_as_missing(
    admin: TestClient, database_url_in_use: str, blank: str
) -> None:
    save(admin, ALEX)
    assert save(admin, {**ALEX, "name": blank}).json()["name"] is None
    assert saved_rows(database_url_in_use) == [{**as_row(ALEX), "name": None}]


@pytest.mark.parametrize("cleared", ["name", "birth_date"])
def test_f9_cleared_detail_stays_cleared(admin: TestClient, cleared: str) -> None:
    save(admin, ALEX)
    changed = save(admin, {**ALEX, cleared: None})
    assert changed.status_code == 200
    expected = {**SAVED_ALEX, cleared: None}
    if cleared == "birth_date":
        expected["age"] = None
    assert admin.get(PROFILE).json() == expected


# Refused details


@pytest.mark.parametrize("value", UNREAL_BIRTH_DATES)
def test_f10_f12_unreal_birth_date_saves_nothing(
    admin: TestClient, database_url_in_use: str, value: Any
) -> None:
    save(admin, ALEX)
    # The name is good, and mustn't be saved without the birth date.
    refused = save(admin, {"name": "Sam Sample", "birth_date": value})
    assert refused.status_code == 422
    assert refused.json() == {"detail": "birth_date_not_real"}
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


@pytest.mark.parametrize(
    ("utc", "accepted", "refused"),
    [
        (datetime(2027, 7, 1, 5, 59, tzinfo=UTC), "2027-06-30", "2027-07-01"),
        (datetime(2027, 7, 1, 6, 0, tzinfo=UTC), "2027-07-01", "2027-07-02"),
    ],
)
def test_f11_f12_birth_date_cannot_be_after_today_in_alberta(
    admin: TestClient,
    database_url_in_use: str,
    clock: Any,
    utc: datetime,
    accepted: str,
    refused: str,
) -> None:
    clock(utc)
    today = save(admin, {**ALEX, "birth_date": accepted})
    assert today.json() == {**SAVED_ALEX, "birth_date": accepted, "age": 0}
    tomorrow = save(admin, {**SAM, "birth_date": refused})
    assert tomorrow.status_code == 422
    assert tomorrow.json() == {"detail": "birth_date_in_future"}
    assert saved_rows(database_url_in_use) == [as_row({**ALEX, "birth_date": accepted})]


@pytest.mark.parametrize(("body", "code"), REFUSED_BODIES)
def test_n3_n4_n5_refusals_hold_only_a_code(
    admin: TestClient,
    database_url_in_use: str,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    body: bytes,
    code: str,
) -> None:
    caplog.set_level("DEBUG")
    save(admin, ALEX)
    refused = admin.put(
        PROFILE,
        headers={**session_headers(admin), "Content-Type": "application/json"},
        content=body,
    )
    assert refused.status_code == 422
    assert refused.json() == {"detail": code}
    assert refused.headers["Cache-Control"] == "no-store"
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]
    captured = capfd.readouterr()
    assert not holds_private_details(captured.out + captured.err + caplog.text)


def test_n5_saved_details_are_not_cached(admin: TestClient) -> None:
    for answer in (save(admin, ALEX), admin.get(PROFILE)):
        assert answer.status_code == 200
        assert answer.headers["Cache-Control"] == "no-store"


# Age


def test_f17_age_changes_at_midnight_in_alberta(admin: TestClient, clock: Any) -> None:
    clock(datetime(2027, 6, 15, 5, 59, tzinfo=UTC))
    assert save(admin, ALEX).json()["age"] == 41
    assert admin.get(PROFILE).json()["age"] == 41
    clock(datetime(2027, 6, 15, 6, 0, tzinfo=UTC))
    assert admin.get(PROFILE).json()["age"] == 42


# Failed saves


def test_f14_n4_save_the_database_fails_changes_nothing(
    admin: TestClient, database_url_in_use: str, failing_saves: None
) -> None:
    save(admin, ALEX)
    # This client answers as the server does, instead of raising the error.
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    failed = save(client, SAM)
    assert failed.status_code == 500
    assert not holds_private_details(failed.text)
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


def test_n3_failed_save_is_logged_without_the_details(
    admin: TestClient,
    failing_saves: None,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("DEBUG")
    # The test client raises the same error that the server logs.
    with pytest.raises(DatabaseError) as failure:
        save(admin, SAM)
    captured = capfd.readouterr()
    logged = "".join(traceback.format_exception(failure.value))
    assert "CheckViolation (23514)" in logged
    assert not holds_private_details(logged + captured.out + captured.err + caplog.text)


# Two saves at once


TRANSACTION_CONTROL = {"BEGIN", "COMMIT", "ROLLBACK"}


def waiting_statement(database_url: str, holder: int) -> str:
    """Wait for a save to be blocked by the holder, and return what it's running."""
    deadline = monotonic() + 30
    while True:
        rows = query(
            database_url,
            "SELECT query FROM pg_stat_activity WHERE %s = ANY(pg_blocking_pids(pid))",
            holder,
        )
        # PostgreSQL can show the transaction's BEGIN before the statement it waits on.
        statements = [
            row["query"] for row in rows if row["query"] not in TRANSACTION_CONTROL
        ]
        if statements:
            statement: str = statements[0]
            return statement
        assert monotonic() < deadline, "The second save never waited for the first"
        sleep(0.01)


def test_waiting_statement_skips_the_begin_shown_before_the_real_statement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    shown = iter([[{"query": "BEGIN"}], [{"query": "BEGIN"}], [{"query": "UPDATE x"}]])
    monkeypatch.setattr(
        "app.features.household_profile.tests.test_routes.query",
        lambda *_: next(shown),
    )
    assert waiting_statement("unused", 1) == "UPDATE x"


def test_f19_n3_second_save_waits_then_replaces_both_details(
    admin: TestClient, database_url_in_use: str
) -> None:
    [household] = query(database_url_in_use, "SELECT id FROM household")
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        psycopg.connect(database_url_in_use) as first,
    ):
        first.execute(SAVE, (household["id"], *ALEX.values()))
        second = executor.submit(save, admin, SAM)
        statement = waiting_statement(database_url_in_use, first.info.backend_pid)
        assert not second.done()
        first.commit()
        assert second.result(timeout=30).json() == SAVED_SAM
    assert saved_rows(database_url_in_use) == [as_row(SAM)]
    # PostgreSQL logs this text when a save fails, so it can't hold the details.
    assert statement.startswith("INSERT INTO household_profile")
    assert not holds_private_details(statement)


def test_f19_two_first_saves_make_one_profile(
    admin: TestClient, database_url_in_use: str
) -> None:
    other = new_client(admin.app)
    local_signin(other, "admin")
    clients = {"Alex": (admin, ALEX), "Sam": (other, SAM)}
    headers = {name: session_headers(client) for name, (client, _) in clients.items()}
    with ThreadPoolExecutor(max_workers=2) as executor:
        for _ in range(10):
            query(database_url_in_use, "DELETE FROM household_profile")
            ready = Barrier(2, timeout=30)

            def save_together(name: str, ready: Barrier = ready) -> int:
                client, body = clients[name]
                ready.wait()
                return client.put(PROFILE, headers=headers[name], json=body).status_code

            assert list(executor.map(save_together, clients)) == [200, 200]
            [row] = saved_rows(database_url_in_use)
            assert row in (as_row(ALEX), as_row(SAM))


# Who can use it


@pytest.mark.parametrize("problem", ["signed out", "expired", "disabled"])
def test_n1_f15_profile_needs_a_current_session(
    admin: TestClient, database_url_in_use: str, problem: str
) -> None:
    save(admin, ALEX)
    headers = session_headers(admin)
    if problem == "signed out":
        admin.post(f"{PREFIX}/api/auth/logout", headers=headers)
    elif problem == "expired":
        query(
            database_url_in_use,
            """UPDATE auth_session SET created_at = now() - interval '1 hour',
               last_seen_at = now() - interval '31 minutes'""",
        )
    else:
        query(database_url_in_use, "UPDATE app_user SET active = false")

    for answer in (admin.get(PROFILE), admin.put(PROFILE, headers=headers, json=SAM)):
        assert answer.status_code == 401
        assert not holds_private_details(answer.text)
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


@pytest.mark.parametrize("token", [None, "wrong"])
def test_n1_save_needs_the_csrf_token(
    admin: TestClient, database_url_in_use: str, token: str | None
) -> None:
    save(admin, ALEX)
    headers = {"Origin": ORIGIN, **({"X-CSRF-Token": token} if token else {})}
    assert admin.put(PROFILE, headers=headers, json=SAM).status_code == 403
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


def test_n2_nobody_can_use_the_profile_while_sign_in_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_MODE", "disabled")
    client = TestClient(create_app(f"{ORIGIN}{PREFIX}"), base_url=ORIGIN)
    assert client.get(PROFILE).status_code == 503
    assert client.put(PROFILE, json=ALEX).status_code == 503


# Updating


def test_n9_account_made_before_the_profile_can_still_sign_in(
    auth_env: Any, database_url_in_use: str
) -> None:
    client: TestClient = auth_env[0]
    config = Config(ROOT / "src/api/alembic.ini")
    command.downgrade(config, "004_link_requester")
    query(
        database_url_in_use,
        """INSERT INTO app_user (id, username, password_hash, household_id)
           SELECT %s, 'earlier', %s, id FROM household""",
        uuid4(),
        hash_password(PASSWORD),
    )
    still_signed_in = new_client(client.app)
    assert local_signin(still_signed_in, "earlier").status_code == 200

    command.upgrade(config, "head")
    signed_in_later = new_client(client.app)
    assert local_signin(signed_in_later, "earlier").status_code == 200
    for earlier in (still_signed_in, signed_in_later):
        assert earlier.get(PROFILE).json() == NOTHING
    assert save(still_signed_in, ALEX).status_code == 200
