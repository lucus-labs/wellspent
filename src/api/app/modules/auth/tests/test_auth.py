import os
import subprocess
import sys
import time
import unicodedata
from collections.abc import Callable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
from uuid import uuid4

import psycopg
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.rows import dict_row
from starlette.requests import Request

from app.main import create_app
from app.modules.auth import auth, bootstrap
from app.modules.auth.security import PASSWORD_HASHER, client_bucket, hash_password

ROOT = Path(__file__).resolve().parents[6]
PREFIX = "/wellspent"
ORIGIN = "https://example.test"
PASSWORD = "correct horse battery staple for tests"
ISSUER = "https://idp.example.test"


@pytest.fixture
def database_url() -> Iterator[str]:
    base = os.getenv("TEST_DATABASE_URL")
    if not base:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL authentication tests")
    schema = f"auth_test_{uuid4().hex}"
    with psycopg.connect(base, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    parsed = urlsplit(base)
    query = parse_qs(parsed.query)
    query["options"] = [f"-csearch_path={schema}"]
    url = urlunsplit(parsed._replace(query=urlencode(query, doseq=True)))
    env = {**os.environ, "DATABASE_URL": url}
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "alembic",
                "-c",
                str(ROOT / "src/api/alembic.ini"),
                "upgrade",
                "head",
            ],
            env=env,
            check=True,
            capture_output=True,
        )
        yield url
    finally:
        with psycopg.connect(base, autocommit=True) as connection:
            connection.execute(
                sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema))
            )


@pytest.fixture
def auth_env(monkeypatch, database_url):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("AUTH_MODE", "both")
    monkeypatch.setenv("AUTH_CSRF_SECRET", "test-csrf-secret-with-more-than-32-bytes")
    monkeypatch.setenv("OIDC_ISSUER", "https://idp.example.test")
    monkeypatch.setenv("OIDC_CLIENT_ID", "client-id")
    monkeypatch.setenv("OIDC_CLIENT_SECRET", "client-secret")
    household_id, user_id = uuid4(), uuid4()
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "INSERT INTO household (id, name) VALUES (%s, %s)", (household_id, "Test")
        )
        connection.execute(
            """INSERT INTO app_user
               (id, username, password_hash, email, email_verified, is_admin, household_id)
               VALUES (%s, 'admin', %s, 'admin@example.test', true, true, %s)""",
            (user_id, hash_password(PASSWORD), household_id),
        )
    with TestClient(create_app(f"{ORIGIN}{PREFIX}"), base_url=ORIGIN) as client:
        yield client, database_url, user_id


@pytest.fixture
def identity_provider(monkeypatch):
    """Replace the provider; tests set the claims it returns."""
    claims: dict = {}

    class FakeOIDC:
        async def authorization_url(self, state, nonce, code_verifier):
            return f"{ISSUER}/authorize?state={state}"

        async def exchange(self, code, nonce, code_verifier):
            return {"iss": ISSUER, "auth_time": time.time(), **claims}

    monkeypatch.setattr(
        "app.modules.auth.auth.oidc_client", lambda settings: FakeOIDC()
    )
    return claims


def new_client(app, address: str = "192.0.2.1") -> TestClient:
    return TestClient(app, base_url=ORIGIN, client=(address, 50000))


def query(database_url: str, statement: str, *parameters):
    with psycopg.connect(database_url, row_factory=dict_row) as connection:
        cursor = connection.execute(statement, parameters)
        return cursor.fetchall() if cursor.description else []


def local_signin(client: TestClient, username: str, password: str = PASSWORD):
    csrf = client.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
    return client.post(
        f"{PREFIX}/api/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        json={"username": username, "password": password},
    )


def session_headers(client: TestClient) -> dict[str, str]:
    csrf = client.get(f"{PREFIX}/api/auth/session").json()["csrf_token"]
    return {"Origin": ORIGIN, "X-CSRF-Token": csrf}


def oidc_flow(client: TestClient, endpoint: str = "start", headers=None) -> str:
    """Run a provider round trip and return the final redirect's query string."""
    if headers is None:
        csrf = client.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
        headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    start = client.post(f"{PREFIX}/api/auth/oidc/{endpoint}", headers=headers)
    assert start.status_code == 200, start.text
    state = parse_qs(urlsplit(start.json()["url"]).query)["state"][0]
    callback = client.get(
        f"{PREFIX}/api/auth/oidc/callback",
        params={"state": state, "code": "test-code"},
        follow_redirects=False,
    )
    assert callback.status_code == 303, callback.text
    location = callback.headers["location"]
    assert location.startswith(f"{ORIGIN}{PREFIX}/")
    return urlsplit(location).query


def add_member(client: TestClient, username: str = "member", **fields) -> str:
    response = client.post(
        f"{PREFIX}/api/admin/users",
        headers=session_headers(client),
        json={"username": username, "password": PASSWORD, **fields},
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def signin(client: TestClient) -> tuple[str, str]:
    csrf = client.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
    response = client.post(
        f"{PREFIX}/api/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        json={"username": "admin", "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    cookie_header = response.headers["set-cookie"]
    assert "HttpOnly" in cookie_header and "Secure" in cookie_header
    assert "SameSite=lax" in cookie_header and f"Path={PREFIX}/" in cookie_header
    session_cookie = client.cookies.get("wellspent_session")
    assert session_cookie
    return client.get(f"{PREFIX}/api/auth/session").json()["csrf_token"], session_cookie


def test_local_login_cookie_csrf_household_and_logout(auth_env):
    client, database_url, _ = auth_env
    assert client.get(f"{PREFIX}/api/household").status_code == 401
    token = client.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
    login = client.post(
        f"{PREFIX}/api/auth/login",
        json={"username": "admin", "password": PASSWORD},
        headers={"Origin": "https://attacker.test", "X-CSRF-Token": token},
    )
    assert login.status_code == 403
    csrf, raw_cookie = signin(client)
    cookie_header = client.post(
        f"{PREFIX}/api/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": token},
        json={"username": "admin", "password": PASSWORD},
    )
    assert cookie_header.status_code == 403  # signin rotated the pre-auth cookie
    assert client.get(f"{PREFIX}/api/household").json()["name"] == "Test"
    assert (
        client.post(f"{PREFIX}/api/auth/logout", headers={"Origin": ORIGIN}).status_code
        == 403
    )
    logout = client.post(
        f"{PREFIX}/api/auth/logout",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    assert logout.status_code == 200
    assert "HttpOnly" in logout.headers["set-cookie"]
    assert "Secure" in logout.headers["set-cookie"]
    client.cookies.set(
        "wellspent_session", raw_cookie, domain="example.test", path=f"{PREFIX}/"
    )
    assert client.get(f"{PREFIX}/api/auth/session").status_code == 401
    with psycopg.connect(database_url) as connection:
        assert (
            connection.execute("SELECT count(*) FROM auth_session").fetchone()[0] == 0
        )


def test_plain_http_cannot_start_authentication(auth_env):
    client, _, _ = auth_env
    with TestClient(client.app, base_url="http://example.test") as insecure:
        assert insecure.get(f"{PREFIX}/api/health").status_code == 200
        assert insecure.get(f"{PREFIX}/api/auth/csrf").status_code == 400
        assert (
            insecure.post(
                f"{PREFIX}/api/auth/login",
                headers={"Origin": ORIGIN},
                json={"username": "admin", "password": PASSWORD},
            ).status_code
            == 400
        )


@pytest.mark.parametrize(
    "issuer",
    [
        "https://",
        "https://user:password@example.test",
        "https://example.test?x=1",
        "http://example.test",
    ],
)
def test_invalid_oidc_issuer_fails_at_startup(auth_env, monkeypatch, issuer):
    monkeypatch.setenv("OIDC_ISSUER", issuer)
    with pytest.raises(ValueError, match="OIDC"):
        create_app(f"{ORIGIN}{PREFIX}")


def test_default_https_port_matches_origin(auth_env):
    with TestClient(create_app(f"{ORIGIN}:443{PREFIX}"), base_url=ORIGIN) as client:
        token = client.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
        response = client.post(
            f"{PREFIX}/api/auth/login",
            headers={"Origin": ORIGIN, "X-CSRF-Token": token},
            json={"username": "admin", "password": PASSWORD},
        )
        assert response.status_code == 200


def test_successful_logins_do_not_trigger_account_lockout(auth_env):
    client, _, _ = auth_env
    for _ in range(6):
        signin(client)


@pytest.mark.parametrize("kind", ["idle", "absolute"])
def test_session_expiration(auth_env, kind):
    client, database_url, _ = auth_env
    signin(client)
    with psycopg.connect(database_url) as connection:
        if kind == "idle":
            connection.execute(
                """UPDATE auth_session SET created_at = now() - interval '1 hour',
                   last_seen_at = now() - interval '31 minutes'"""
            )
        else:
            connection.execute(
                """UPDATE auth_session SET created_at = now() - interval '13 hours',
                   last_seen_at = now() - interval '2 hours',
                   absolute_expires_at = now() - interval '1 second'"""
            )
    assert client.get(f"{PREFIX}/api/auth/session").status_code == 401


def test_admin_creation_reset_disable_and_last_admin(auth_env):
    client, _, admin_id = auth_env
    csrf, _ = signin(client)
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    assert (
        client.post(
            f"{PREFIX}/api/admin/users/{admin_id}/disable", headers=headers
        ).status_code
        == 409
    )
    response = client.post(
        f"{PREFIX}/api/admin/users",
        headers=headers,
        json={
            "username": "member",
            "email": "member@example.test",
            "password": PASSWORD,
        },
    )
    assert response.status_code == 200, response.text
    user_id = response.json()["id"]
    reset = client.post(
        f"{PREFIX}/api/admin/users/{user_id}/reset",
        headers=headers,
        json={"password": "another sufficiently long passphrase"},
    )
    assert reset.status_code == 200
    assert (
        client.post(
            f"{PREFIX}/api/admin/users/{user_id}/disable", headers=headers
        ).status_code
        == 200
    )


@pytest.mark.parametrize(
    ("email", "verified", "linked"),
    [
        ("admin@example.test", True, True),
        ("admin@example.test", False, False),
        ("other@example.test", True, False),
        (None, True, False),
    ],
)
def test_oidc_auto_matching_requires_verified_existing_email(
    auth_env, monkeypatch, email, verified, linked
):
    client, database_url, user_id = auth_env

    class FakeOIDC:
        async def authorization_url(self, state, nonce, code_verifier):
            return f"https://idp.example.test/authorize?state={state}"

        async def exchange(self, code, nonce, code_verifier):
            return {
                "iss": "https://idp.example.test",
                "sub": "verified-subject",
                "email": email,
                "email_verified": verified,
                "auth_time": time.time(),
            }

    monkeypatch.setattr(
        "app.modules.auth.auth.oidc_client", lambda settings: FakeOIDC()
    )
    csrf = client.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
    start = client.post(
        f"{PREFIX}/api/auth/oidc/start",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
    )
    assert start.status_code == 200, start.text
    state = parse_qs(urlsplit(start.json()["url"]).query)["state"][0]
    callback = client.get(
        f"{PREFIX}/api/auth/oidc/callback",
        params={"state": state, "code": "test-code"},
        follow_redirects=False,
    )
    assert callback.status_code == 303, callback.text
    failure = f"{ORIGIN}{PREFIX}/?auth_error="
    assert callback.headers["location"] == (
        f"{ORIGIN}{PREFIX}/" if linked else f"{failure}not_authorized"
    )
    assert ("wellspent_session" in client.cookies) is linked
    replay = client.get(
        f"{PREFIX}/api/auth/oidc/callback",
        params={"state": state, "code": "test-code"},
        follow_redirects=False,
    )
    assert replay.headers["location"] == f"{failure}invalid_response"
    with psycopg.connect(database_url, row_factory=dict_row) as connection:
        row = connection.execute("SELECT user_id FROM oidc_identity").fetchone()
    assert (row["user_id"] if row else None) == (user_id if linked else None)


def test_route_inventory_is_denied_by_default(auth_env):
    client, _, user_id = auth_env

    @client.app.get("/api/future-data")
    def future_data():
        return {"secret": "must not be public"}

    @client.app.post("/api/future-data")
    def update_future_data():
        return {"status": "ok"}

    for method, path in [
        ("GET", "/api/auth/session"),
        ("GET", "/api/household"),
        ("GET", "/api/admin/users"),
        ("GET", "/api/admin/link-requests"),
        ("GET", "/api/future-data"),
        ("POST", "/api/future-data"),
        ("POST", "/api/auth/logout"),
        ("POST", "/api/auth/password"),
        ("POST", "/api/auth/oidc/link/start"),
        ("POST", "/api/admin/users"),
        ("POST", f"/api/admin/users/{user_id}/reset"),
        ("POST", f"/api/admin/users/{user_id}/email"),
        ("POST", f"/api/admin/users/{user_id}/disable"),
        ("POST", f"/api/admin/users/{user_id}/identities/unlink"),
        ("POST", f"/api/admin/link-requests/{uuid4()}/approve"),
    ]:
        assert client.request(method, f"{PREFIX}{path}").status_code == 401, path
    csrf, _ = signin(client)
    assert client.post(f"{PREFIX}/api/future-data").status_code == 403
    assert (
        client.post(
            f"{PREFIX}/api/future-data",
            headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        ).status_code
        == 200
    )


def test_local_non_admin_denied_and_reset_revokes_session(auth_env):
    admin, database_url, _ = auth_env
    csrf, _ = signin(admin)
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    response = admin.post(
        f"{PREFIX}/api/admin/users",
        headers=headers,
        json={"username": "member", "password": PASSWORD},
    )
    assert response.status_code == 200
    user_id = response.json()["id"]
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "UPDATE app_user SET must_change_password = false WHERE id = %s",
            (user_id,),
        )
    with TestClient(admin.app, base_url=ORIGIN) as member:
        token = member.get(f"{PREFIX}/api/auth/csrf").json()["csrf_token"]
        login = member.post(
            f"{PREFIX}/api/auth/login",
            headers={"Origin": ORIGIN, "X-CSRF-Token": token},
            json={"username": "member", "password": PASSWORD},
        )
        assert login.status_code == 200
        assert member.get(f"{PREFIX}/api/admin/users").status_code == 403
        assert member.get(f"{PREFIX}/api/household").status_code == 200
        assert (
            admin.post(
                f"{PREFIX}/api/admin/users/{user_id}/reset",
                headers=headers,
                json={"password": "another sufficiently long passphrase"},
            ).status_code
            == 200
        )
        assert member.get(f"{PREFIX}/api/auth/session").status_code == 401


def test_email_verification_and_recent_admin_authentication(auth_env):
    client, database_url, user_id = auth_env
    csrf, _ = signin(client)
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    endpoint = f"{PREFIX}/api/admin/users/{user_id}/email"
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "UPDATE auth_session SET authenticated_at = now() - interval '6 minutes'"
        )
    assert (
        client.post(
            endpoint,
            headers=headers,
            json={"email": "new@example.test", "verified": True},
        ).status_code
        == 403
    )
    csrf, _ = signin(client)
    headers["X-CSRF-Token"] = csrf
    assert (
        client.post(
            endpoint,
            headers=headers,
            json={"email": "new@example.test", "verified": False},
        ).status_code
        == 200
    )
    assert client.get(f"{PREFIX}/api/auth/session").status_code == 401
    with psycopg.connect(database_url, row_factory=dict_row) as connection:
        user = connection.execute(
            "SELECT email, email_verified FROM app_user WHERE id = %s", (user_id,)
        ).fetchone()
    assert user == {"email": "new@example.test", "email_verified": False}


def test_explicit_link_requires_proof_then_admin_approval(auth_env, monkeypatch):
    client, database_url, user_id = auth_env

    class FakeOIDC:
        async def authorization_url(self, state, nonce, code_verifier):
            return f"https://idp.example.test/authorize?state={state}"

        async def exchange(self, code, nonce, code_verifier):
            return {"iss": "https://idp.example.test", "sub": "linked-subject"}

    monkeypatch.setattr(
        "app.modules.auth.auth.oidc_client", lambda settings: FakeOIDC()
    )
    csrf, _ = signin(client)
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    start = client.post(f"{PREFIX}/api/auth/oidc/link/start", headers=headers)
    assert start.status_code == 200, start.text
    state = parse_qs(urlsplit(start.json()["url"]).query)["state"][0]
    assert (
        client.get(
            f"{PREFIX}/api/auth/oidc/callback",
            params={"state": state, "code": "proof"},
            follow_redirects=False,
        ).status_code
        == 303
    )
    with psycopg.connect(database_url) as connection:
        assert (
            connection.execute("SELECT count(*) FROM oidc_identity").fetchone()[0] == 0
        )
    pending = client.get(f"{PREFIX}/api/admin/link-requests").json()
    assert len(pending) == 1
    approval = client.post(
        f"{PREFIX}/api/admin/link-requests/{pending[0]['id']}/approve",
        headers=headers,
        json={"user_id": str(user_id)},
    )
    assert approval.status_code == 200
    assert client.get(f"{PREFIX}/api/auth/session").status_code == 401
    with psycopg.connect(database_url, row_factory=dict_row) as connection:
        identity = connection.execute(
            "SELECT issuer, subject, user_id FROM oidc_identity"
        ).fetchone()
    assert identity == {
        "issuer": "https://idp.example.test",
        "subject": "linked-subject",
        "user_id": user_id,
    }


@pytest.mark.parametrize("method", ["local", "oidc"])
def test_bootstrap_is_one_time(database_url, monkeypatch, tmp_path, method):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("PUBLIC_BASE_URL", f"{ORIGIN}{PREFIX}")
    monkeypatch.setenv("AUTH_MODE", method)
    monkeypatch.setenv("AUTH_CSRF_SECRET", "test-csrf-secret-with-more-than-32-bytes")
    if method == "local":
        monkeypatch.setattr("builtins.input", lambda prompt: "initial-admin")
        monkeypatch.setattr("getpass.getpass", lambda prompt: PASSWORD)
    else:
        monkeypatch.setenv("OIDC_ISSUER", "https://idp.example.test")
        monkeypatch.setenv("OIDC_CLIENT_ID", "client-id")
        monkeypatch.setenv("OIDC_CLIENT_SECRET", "client-secret")
        secret = tmp_path / "bootstrap.json"
        secret.write_text(
            '{"issuer":"https://idp.example.test","subject":"admin-sub","username":"initial-admin"}'
        )
        monkeypatch.setenv("OIDC_BOOTSTRAP_FILE", str(secret))
    monkeypatch.setattr(sys, "argv", ["bootstrap", method])
    bootstrap.main()
    with pytest.raises(RuntimeError, match="already been completed"):
        bootstrap.main()
    with psycopg.connect(database_url) as connection:
        assert connection.execute("SELECT count(*) FROM app_user").fetchone()[0] == 1
        assert (
            connection.execute("SELECT count(*) FROM auth_bootstrap").fetchone()[0] == 1
        )
        count = connection.execute("SELECT count(*) FROM oidc_identity").fetchone()[0]
        assert count == (1 if method == "oidc" else 0)


def test_second_identity_with_the_same_email_is_not_linked(auth_env, identity_provider):
    client, database_url, _ = auth_env
    identity_provider.update(
        sub="original", email="admin@example.test", email_verified=True
    )
    assert oidc_flow(new_client(client.app)) == ""
    identity_provider["sub"] = "reassigned"
    other = new_client(client.app)
    assert oidc_flow(other) == "auth_error=not_authorized"
    assert "wellspent_session" not in other.cookies
    subjects = query(database_url, "SELECT subject FROM oidc_identity")
    assert subjects == [{"subject": "original"}]


def test_non_ascii_username_can_sign_in_in_either_unicode_form(auth_env):
    client, _, _ = auth_env
    signin(client)
    add_member(client, unicodedata.normalize("NFD", "josé"))
    for form in ("NFC", "NFD"):
        username = unicodedata.normalize(form, "josé")
        response = local_signin(new_client(client.app), username)
        assert response.status_code == 200, response.text
    assert local_signin(new_client(client.app), "a\x00b").status_code == 422


def test_oidc_only_user_requests_access_then_admin_approves(
    auth_env, identity_provider, monkeypatch
):
    _, database_url, admin_id = auth_env
    monkeypatch.setenv("AUTH_MODE", "oidc")
    app = create_app(f"{ORIGIN}{PREFIX}")
    query(
        database_url,
        "INSERT INTO oidc_identity VALUES (%s, 'admin-sub', %s)",
        ISSUER,
        admin_id,
    )
    admin, member = new_client(app), new_client(app)
    identity_provider["sub"] = "admin-sub"
    assert oidc_flow(admin) == ""
    member_id = add_member(admin, email="member@example.test")

    identity_provider.update(
        sub="member-sub",
        email="member@example.test",
        email_verified=False,
        preferred_username="mem\u202eber\n",
    )
    assert oidc_flow(member) == "auth_error=not_authorized"
    for _ in range(2):
        assert oidc_flow(member, "access/start") == "auth_notice=link_requested"
    assert member.get(f"{PREFIX}/api/household").status_code == 401
    assert oidc_flow(member) == "auth_error=not_authorized"

    pending = admin.get(f"{PREFIX}/api/admin/link-requests").json()
    assert len(pending) == 1
    link_id = pending[0].pop("id")
    assert pending[0] == {
        "issuer": ISSUER,
        "subject": "member-sub",
        "requester_id": None,
        "requester": None,
        "claimed_name": "member",
        "claimed_email": "member@example.test",
    }
    approve = f"{PREFIX}/api/admin/link-requests/{link_id}/approve"
    headers = session_headers(admin)
    body = {"user_id": member_id}
    assert admin.post(approve, headers=headers, json=body).status_code == 200
    assert admin.post(approve, headers=headers, json=body).status_code == 404
    assert oidc_flow(member) == ""
    assert (
        member.get(f"{PREFIX}/api/auth/session").json()["user"]["username"] == "member"
    )
    assert oidc_flow(member, "access/start") == "auth_error=already_linked"


def test_session_link_records_requester_and_needs_recent_authentication(
    auth_env, identity_provider
):
    client, database_url, user_id = auth_env
    signin(client)
    headers = session_headers(client)
    identity_provider["sub"] = "linked-subject"
    query(
        database_url,
        "UPDATE auth_session SET authenticated_at = now() - interval '6 minutes'",
    )
    stale = client.post(f"{PREFIX}/api/auth/oidc/link/start", headers=headers)
    assert stale.status_code == 403
    query(database_url, "UPDATE auth_session SET authenticated_at = now()")
    assert oidc_flow(client, "link/start", headers) == "auth_notice=link_requested"
    pending = client.get(f"{PREFIX}/api/admin/link-requests").json()
    assert [(row["requester"], row["requester_id"]) for row in pending] == [
        ("admin", str(user_id))
    ]


def test_unlinked_identity_loses_access_and_cannot_relink_itself(
    auth_env, identity_provider
):
    client, _, _ = auth_env
    signin(client)
    member_id = add_member(client, email="member@example.test")
    identity_provider.update(
        sub="member-sub", email="member@example.test", email_verified=True
    )
    member = new_client(client.app)
    assert oidc_flow(member) == ""
    identity = {"issuer": ISSUER, "subject": "member-sub"}
    users = {
        user["username"]: user
        for user in client.get(f"{PREFIX}/api/admin/users").json()
    }
    assert users["member"]["identities"] == [identity]
    assert users["admin"]["identities"] == []
    unlink = f"{PREFIX}/api/admin/users/{member_id}/identities/unlink"
    headers = session_headers(client)
    assert client.post(unlink, headers=headers, json=identity).status_code == 200
    assert client.post(unlink, headers=headers, json=identity).status_code == 404
    assert member.get(f"{PREFIX}/api/auth/session").status_code == 401
    assert oidc_flow(member) == "auth_error=not_authorized"


def test_temporary_password_only_restricts_local_sessions(auth_env, identity_provider):
    client, _, _ = auth_env
    signin(client)
    add_member(client, email="member@example.test")
    local, oidc = new_client(client.app), new_client(client.app)
    assert local_signin(local, "member").status_code == 200
    assert local.get(f"{PREFIX}/api/household").status_code == 403
    identity_provider.update(
        sub="member-sub", email="member@example.test", email_verified=True
    )
    assert oidc_flow(oidc) == ""
    assert oidc.get(f"{PREFIX}/api/household").status_code == 200


def test_last_administrator_sign_in_identity_cannot_be_unlinked(
    auth_env, identity_provider, monkeypatch
):
    _, database_url, admin_id = auth_env
    monkeypatch.setenv("AUTH_MODE", "oidc")
    admin = new_client(create_app(f"{ORIGIN}{PREFIX}"))
    identity = {"issuer": ISSUER, "subject": "admin-sub"}
    query(
        database_url,
        "INSERT INTO oidc_identity VALUES (%s, 'admin-sub', %s)",
        ISSUER,
        admin_id,
    )
    identity_provider["sub"] = "admin-sub"
    assert oidc_flow(admin) == ""
    response = admin.post(
        f"{PREFIX}/api/admin/users/{admin_id}/identities/unlink",
        headers=session_headers(admin),
        json=identity,
    )
    assert response.status_code == 409
    assert len(query(database_url, "SELECT 1 FROM oidc_identity")) == 1


@pytest.mark.parametrize(
    ("mode", "local", "oidc"),
    [
        ("local", True, False),
        ("oidc", False, True),
        ("both", True, True),
        ("disabled", False, False),
    ],
)
def test_only_configured_sign_in_methods_work(auth_env, monkeypatch, mode, local, oidc):
    async def authorization_url(self, state, nonce, code_verifier):
        return f"{ISSUER}/authorize?state={state}"

    monkeypatch.setattr(
        "app.modules.auth.oidc.OIDCClient.authorization_url", authorization_url
    )
    monkeypatch.setenv("AUTH_MODE", mode)
    client = new_client(create_app(f"{ORIGIN}{PREFIX}"))
    assert client.get(f"{PREFIX}/api/auth/config").json() == {
        "local": local,
        "oidc": oidc,
    }
    csrf = client.get(f"{PREFIX}/api/auth/csrf").json().get("csrf_token", "")
    headers = {"Origin": ORIGIN, "X-CSRF-Token": csrf}
    started = client.post(f"{PREFIX}/api/auth/oidc/start", headers=headers)
    assert (started.status_code == 200) is oidc
    csrf = client.get(f"{PREFIX}/api/auth/csrf").json().get("csrf_token", "")
    login = client.post(
        f"{PREFIX}/api/auth/login",
        headers={"Origin": ORIGIN, "X-CSRF-Token": csrf},
        json={"username": "admin", "password": PASSWORD},
    )
    assert (login.status_code == 200) is local
    assert (client.get(f"{PREFIX}/api/household").status_code == 200) is local


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("AUTH_MODE", "none", "AUTH_MODE"),
        ("AUTH_CSRF_SECRET", "short", "AUTH_CSRF_SECRET"),
        ("DATABASE_URL", "", "DATABASE_URL"),
        ("DATABASE_URL", "postgresql://u:wellspent@db/x", "database password"),
        ("DATABASE_URL", "postgresql://u:replace-me@db/x", "database password"),
        ("OIDC_CLIENT_ID", "", "OIDC"),
        ("OIDC_CLIENT_SECRET", "", "OIDC"),
        ("OIDC_CA", "not a certificate", "OIDC_CA"),
        ("AUTH_IDLE_SECONDS", "43201", "session expiration"),
        ("AUTH_ABSOLUTE_SECONDS", "0", "session expiration"),
    ],
)
def test_invalid_configuration_fails_at_startup(
    auth_env, monkeypatch, name, value, message
):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match=message):
        create_app(f"{ORIGIN}{PREFIX}")


def test_authentication_requires_https_public_url(auth_env):
    with pytest.raises(ValueError, match="HTTPS"):
        create_app(f"http://example.test{PREFIX}")


def test_inactive_account_is_refused_by_every_sign_in_path(auth_env, identity_provider):
    client, database_url, _ = auth_env
    signin(client)
    member_id = add_member(client, email="member@example.test")
    query(database_url, "UPDATE app_user SET must_change_password = false")
    member = new_client(client.app)
    assert local_signin(member, "member").status_code == 200
    assert member.get(f"{PREFIX}/api/household").status_code == 200

    # Deactivate directly so the still-present session must be rechecked.
    query(database_url, "UPDATE app_user SET active = false WHERE id = %s", member_id)
    assert member.get(f"{PREFIX}/api/household").status_code == 401
    assert local_signin(new_client(client.app), "member").status_code == 401
    identity_provider.update(
        sub="member-sub", email="member@example.test", email_verified=True
    )
    assert oidc_flow(new_client(client.app)) == "auth_error=not_authorized"
    query(
        database_url,
        "INSERT INTO oidc_identity VALUES (%s, 'member-sub', %s)",
        ISSUER,
        member_id,
    )
    identity_provider["email"] = "admin@example.test"
    assert oidc_flow(new_client(client.app)) == "auth_error=not_authorized"


def test_one_client_cannot_lock_an_account_for_everyone(auth_env):
    client, database_url, _ = auth_env
    attacker = new_client(client.app, "198.51.100.7")
    statuses = [local_signin(attacker, "admin", "wrong").status_code for _ in range(12)]
    assert statuses == [401] * 5 + [429] * 7
    assert local_signin(attacker, "admin").status_code == 429
    assert (
        local_signin(new_client(client.app, "203.0.113.9"), "admin").status_code == 200
    )

    # The account-wide allowance still stops guessing spread over many clients.
    query(database_url, "UPDATE auth_rate_limit SET attempts = 50 WHERE attempts = 6")
    assert (
        local_signin(new_client(client.app, "203.0.113.10"), "admin").status_code == 429
    )


@pytest.mark.parametrize(
    ("address", "bucket"),
    [
        ("192.0.2.1", "192.0.2.1"),
        ("::ffff:192.0.2.1", "192.0.2.1"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        ("testclient", "testclient"),
    ],
)
def test_client_bucket(address, bucket):
    assert client_bucket(Request({"type": "http", "client": (address, 1)})) == bucket


def test_outdated_password_hash_is_upgraded_at_sign_in(auth_env):
    client, database_url, user_id = auth_env
    old = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash(PASSWORD)
    query(
        database_url,
        "UPDATE app_user SET password_hash = %s WHERE id = %s",
        old,
        user_id,
    )
    for _ in range(2):
        signin(client)
    stored = query(database_url, "SELECT password_hash FROM app_user")[0]
    assert stored["password_hash"] != old
    assert not PASSWORD_HASHER.check_needs_rehash(stored["password_hash"])


@pytest.mark.parametrize(
    "password",
    ["too short", "a" * 15, "passwordpassword", "maximilian12345", "x" * 257],
)
def test_guessable_passwords_are_rejected(password):
    with pytest.raises(ValueError, match="Password"):
        hash_password(password, ("maximilian",))


def test_wrong_current_password_keeps_the_session(auth_env):
    client, _, _ = auth_env
    signin(client)
    response = client.post(
        f"{PREFIX}/api/auth/password",
        headers=session_headers(client),
        json={"current_password": "wrong", "new_password": f"{PASSWORD} two"},
    )
    assert response.status_code == 403
    assert response.json() == {"detail": "Current password is incorrect"}
    assert client.get(f"{PREFIX}/api/auth/session").status_code == 200


@pytest.mark.parametrize(
    ("parameters", "code"),
    [
        ({"error": "access_denied", "state": "x"}, "provider_failed"),
        ({"state": "a\x00b", "code": "x"}, "invalid_response"),
        ({}, "invalid_response"),
    ],
)
def test_failed_callback_returns_to_the_application(auth_env, parameters, code):
    client, _, _ = auth_env
    client.get(f"{PREFIX}/api/auth/csrf")
    response = client.get(
        f"{PREFIX}/api/auth/oidc/callback", params=parameters, follow_redirects=False
    )
    assert response.status_code == 303
    assert response.headers["location"] == f"{ORIGIN}{PREFIX}/?auth_error={code}"


def test_sign_in_purges_expired_records(auth_env):
    client, database_url, _ = auth_env
    signin(client)
    query(
        database_url,
        """UPDATE auth_session SET created_at = now() - interval '2 days',
           last_seen_at = now() - interval '2 days'""",
    )
    query(
        database_url,
        "INSERT INTO auth_rate_limit VALUES ('old', 1, now() - interval '1 hour')",
    )
    query(
        database_url,
        """INSERT INTO oidc_link_request (id, issuer, subject, created_at, expires_at)
           VALUES (%s, 'i', 's', now() - interval '2 days', now() - interval '1 day')""",
        uuid4(),
    )
    assert local_signin(new_client(client.app), "admin").status_code == 200
    assert len(query(database_url, "SELECT 1 FROM auth_session")) == 1
    assert not query(database_url, "SELECT 1 FROM oidc_link_request")
    assert not query(database_url, "SELECT 1 FROM auth_rate_limit WHERE bucket = 'old'")


def test_local_session_ends_when_local_sign_in_is_disabled(auth_env, monkeypatch):
    client, _, _ = auth_env
    _, cookie = signin(client)
    monkeypatch.setenv("AUTH_MODE", "oidc")
    restarted = new_client(create_app(f"{ORIGIN}{PREFIX}"))
    restarted.cookies.set(
        "wellspent_session", cookie, domain="example.test", path=f"{PREFIX}/"
    )
    assert restarted.get(f"{PREFIX}/api/auth/session").status_code == 401


def run_once_after(monkeypatch, name: str, action: Callable[[], object]) -> None:
    """Run an action between a sign-in's credential check and its session insert."""
    original = getattr(auth, name)
    pending = [action]

    def wrapper(*args):
        result = original(*args)
        if pending:
            pending.pop()()
        return result

    monkeypatch.setattr(auth, name, wrapper)


def change_password(client: TestClient, new_password: str) -> None:
    response = client.post(
        f"{PREFIX}/api/auth/password",
        headers=session_headers(client),
        json={"current_password": PASSWORD, "new_password": new_password},
    )
    assert response.status_code == 200, response.text


def wait_until_blocked(database_url: str, request: Future) -> None:
    """Wait until the request finishes or its database session waits on a lock."""
    deadline = time.monotonic() + 30
    while not request.done() and not query(
        database_url,
        """SELECT 1 FROM pg_stat_activity WHERE datname = current_database()
           AND cardinality(pg_blocking_pids(pid)) > 0""",
    ):
        assert time.monotonic() < deadline, "Request neither finished nor blocked"
        time.sleep(0.01)


def test_password_change_after_login_check_prevents_session(auth_env, monkeypatch):
    client, database_url, _ = auth_env
    signin(client)
    new_password = f"{PASSWORD} two"
    run_once_after(
        monkeypatch, "verify_password", lambda: change_password(client, new_password)
    )
    late = new_client(client.app)
    response = local_signin(late, "admin")
    assert late.get(f"{PREFIX}/api/auth/session").status_code == 401
    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid username or password"}
    assert not query(database_url, "SELECT 1 FROM auth_session")
    assert local_signin(late, "admin", new_password).status_code == 200


def test_login_waits_for_password_change_in_progress(auth_env, monkeypatch):
    client, database_url, _ = auth_env
    signin(client)
    late = new_client(client.app)
    original = auth.validated_password
    with ThreadPoolExecutor(max_workers=1) as executor:
        logins = []

        def start_login_while_row_is_locked(password, username):
            logins.append(executor.submit(local_signin, late, "admin"))
            wait_until_blocked(database_url, logins[0])
            return original(password, username)

        monkeypatch.setattr(auth, "validated_password", start_login_while_row_is_locked)
        change_password(client, f"{PASSWORD} two")
        response = logins[0].result(timeout=30)
    assert late.get(f"{PREFIX}/api/auth/session").status_code == 401
    assert response.status_code == 401
    assert not query(database_url, "SELECT 1 FROM auth_session")


def test_concurrent_hash_upgrade_does_not_reject_login(auth_env, monkeypatch):
    client, database_url, _ = auth_env
    upgraded = PASSWORD_HASHER.hash(PASSWORD)
    run_once_after(
        monkeypatch,
        "verify_password",
        lambda: query(database_url, "UPDATE app_user SET password_hash = %s", upgraded),
    )
    assert local_signin(client, "admin").status_code == 200
    assert client.get(f"{PREFIX}/api/auth/session").status_code == 200


def test_unlink_after_identity_match_prevents_session(
    auth_env, identity_provider, monkeypatch
):
    client, database_url, _ = auth_env
    signin(client)
    member_id = add_member(client, email="member@example.test")
    identity_provider.update(
        sub="member-sub", email="member@example.test", email_verified=True
    )

    def unlink():
        response = client.post(
            f"{PREFIX}/api/admin/users/{member_id}/identities/unlink",
            headers=session_headers(client),
            json={"issuer": ISSUER, "subject": "member-sub"},
        )
        assert response.status_code == 200, response.text

    run_once_after(monkeypatch, "match_identity", unlink)
    member = new_client(client.app)
    outcome = oidc_flow(member)
    assert member.get(f"{PREFIX}/api/auth/session").status_code == 401
    assert outcome == "auth_error=not_authorized"
    assert not query(
        database_url, "SELECT 1 FROM auth_session WHERE user_id = %s", member_id
    )
