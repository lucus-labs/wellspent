"""Open the profile by itself once for each account.

Test names start with the criterion they cover, from the household profile feature.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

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
    oidc_flow,
    query,
    session_headers,
    signin,
)

PROFILE = f"{PREFIX}/api/household-profile"
FIRST_OPEN = f"{PROFILE}/first-open"
NEW_PASSWORD = "another long passphrase for tests"


@pytest.fixture
def admin(auth_env: Any) -> TestClient:
    client: TestClient = auth_env[0]
    signin(client)
    return client


@pytest.fixture
def database_url_in_use(auth_env: Any) -> str:
    url: str = auth_env[1]
    return url


def claim(client: TestClient) -> Any:
    return client.post(FIRST_OPEN, headers=session_headers(client))


def opens(client: TestClient) -> bool:
    answer = claim(client)
    assert answer.status_code == 200, answer.text
    assert answer.headers["Cache-Control"] == "no-store"
    body = answer.json()
    assert list(body) == ["open"]
    result: bool = body["open"]
    assert isinstance(result, bool)
    return result


def opened_accounts(database_url: str) -> list[UUID]:
    return [
        row["user_id"] for row in query(database_url, "SELECT * FROM profile_opened")
    ]


def another_device(client: TestClient, username: str = "admin") -> TestClient:
    device = new_client(client.app)
    assert local_signin(device, username).status_code == 200
    return device


def member_with_own_password(admin: TestClient) -> TestClient:
    add_member(admin)
    member = another_device(admin, "member")
    change_password(member, NEW_PASSWORD)
    assert local_signin(member, "member", NEW_PASSWORD).status_code == 200
    return member


# The first time


def test_f1_opens_for_the_first_administrator_and_an_added_account(
    admin: TestClient, auth_env: Any, database_url_in_use: str
) -> None:
    assert opens(admin)
    assert opened_accounts(database_url_in_use) == [auth_env[2]]
    assert opens(member_with_own_password(admin))


def test_f1_waits_until_a_temporary_password_is_changed(
    admin: TestClient, database_url_in_use: str
) -> None:
    add_member(admin)
    member = another_device(admin, "member")
    assert claim(member).status_code == 403
    assert opened_accounts(database_url_in_use) == []

    change_password(member, NEW_PASSWORD)
    assert local_signin(member, "member", NEW_PASSWORD).status_code == 200
    assert opens(member)


def test_f1_opens_after_signing_in_through_an_identity_provider(
    admin: TestClient, identity_provider: dict[str, Any]
) -> None:
    add_member(admin, email="member@example.test")
    identity_provider.update(
        sub="member-sub", email="member@example.test", email_verified=True
    )
    member = new_client(admin.app)
    assert oidc_flow(member) == ""
    assert opens(member)
    assert not opens(member)


# Only once


def test_f24_four_claims_at_once_open_it_once(
    admin: TestClient, database_url_in_use: str
) -> None:
    devices = [admin, *(another_device(admin) for _ in range(3))]
    headers = [session_headers(device) for device in devices]
    with ThreadPoolExecutor(max_workers=4) as executor:
        for _ in range(10):
            query(database_url_in_use, "DELETE FROM profile_opened")
            ready = Barrier(4, timeout=30)

            def claim_together(number: int, ready: Barrier = ready) -> bool:
                ready.wait()
                answer = devices[number].post(FIRST_OPEN, headers=headers[number])
                assert answer.status_code == 200, answer.text
                result: bool = answer.json()["open"]
                return result

            answers = list(executor.map(claim_together, range(4)))
            assert sorted(answers) == [False, False, False, True]


def test_f24_never_opens_again_even_without_a_save(admin: TestClient) -> None:
    assert opens(admin)
    assert not opens(admin)
    assert not opens(another_device(admin))
    signed_out = admin.post(f"{PREFIX}/api/auth/logout", headers=session_headers(admin))
    assert signed_out.status_code == 200
    signin(admin)
    assert not opens(admin)


def test_f24_a_claim_the_database_fails_is_not_used_up(
    admin: TestClient, database_url_in_use: str
) -> None:
    query(
        database_url_in_use,
        "ALTER TABLE profile_opened ADD CONSTRAINT refuse CHECK (user_id IS NULL)",
    )
    # This client answers as the server does, instead of raising the error.
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    assert claim(client).status_code == 500
    assert opened_accounts(database_url_in_use) == []

    query(database_url_in_use, "ALTER TABLE profile_opened DROP CONSTRAINT refuse")
    assert opens(client)


# Households and accounts that already exist


def test_f25_opens_for_another_account_when_the_profile_is_saved(
    admin: TestClient,
) -> None:
    assert opens(admin)
    alex = {"name": "Alex Example", "birth_date": "1985-06-15"}
    saved = admin.put(PROFILE, headers=session_headers(admin), json=alex)
    assert saved.status_code == 200
    member = member_with_own_password(admin)
    assert opens(member)
    read = member.get(PROFILE).json()
    assert read == saved.json()
    assert {field: read[field] for field in alex} == alex


def test_f26_n9_opens_once_for_an_account_made_before_the_update(
    auth_env: Any, database_url_in_use: str
) -> None:
    client: TestClient = auth_env[0]
    config = Config(ROOT / "src/api/alembic.ini")
    command.downgrade(config, "005_household_profile")
    query(
        database_url_in_use,
        """INSERT INTO app_user (id, username, password_hash, household_id)
           SELECT %s, 'earlier', %s, id FROM household""",
        uuid4(),
        hash_password(PASSWORD),
    )
    still_signed_in = another_device(client, "earlier")

    command.upgrade(config, "006_profile_opened")
    assert opens(still_signed_in)
    assert not opens(still_signed_in)
    assert not opens(another_device(client, "earlier"))


# Who can use it


@pytest.mark.parametrize("problem", ["signed out", "expired", "disabled"])
def test_n1_claim_needs_a_current_session(
    admin: TestClient, database_url_in_use: str, problem: str
) -> None:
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
    assert admin.post(FIRST_OPEN, headers=headers).status_code == 401
    assert opened_accounts(database_url_in_use) == []


@pytest.mark.parametrize("token", [None, "wrong"])
def test_n1_claim_needs_the_csrf_token(
    admin: TestClient, database_url_in_use: str, token: str | None
) -> None:
    headers = {"Origin": ORIGIN, **({"X-CSRF-Token": token} if token else {})}
    assert admin.post(FIRST_OPEN, headers=headers).status_code == 403
    assert opened_accounts(database_url_in_use) == []


def test_n2_nobody_can_claim_while_sign_in_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_MODE", "disabled")
    client = TestClient(create_app(f"{ORIGIN}{PREFIX}"), base_url=ORIGIN)
    assert client.post(FIRST_OPEN).status_code == 503
