import asyncio
import json
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from time import monotonic, sleep
from urllib.parse import quote
from uuid import uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

from app.features.household_profile.tests.conftest import (
    admin,
    auth_env,
    clock,
    database_url_in_use,
)
from app.features.household_profile.tests.test_routes import (
    neighbour_in_another_household,
)
from app.features.pay import read_year, routes
from app.features.pay.tests.test_input import NO_SALARY, WEEKLY
from app.main import create_app
from app.modules.auth.tests.test_auth import (
    ORIGIN,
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

__all__ = ["admin", "auth_env", "clock", "database_url_in_use"]
PAY = f"{PREFIX}/api/pay"
PROFILE = f"{PREFIX}/api/household-profile"
OWNER = f"{PAY}/2027/owner"
YEAR = f"{PAY}/2027"


def write(client, path=OWNER, body=WEEKLY):
    return client.put(path, json=body, headers=session_headers(client))


def remove(client, path=OWNER):
    return client.delete(path, headers=session_headers(client))


def added_adult(client):
    adult = str(uuid4())
    response = client.post(
        f"{PROFILE}/second-adult",
        headers=session_headers(client),
        json={"id": adult, "name": None, "birth_date": None},
    )
    assert response.status_code == 200
    return adult


def check_shape(response):
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    page = response.json()
    assert set(page) == {"year", "years", "has_rules", "adults"}
    for adult in page["adults"]:
        assert set(adult) == {"role", "id", "name", "age_note", "pay", "estimate"}
        saved = adult["pay"]
        if saved is not None:
            if saved["no_salary"]:
                assert saved == {"no_salary": True}
            else:
                assert set(saved) == {
                    "no_salary",
                    "salary",
                    "schedule",
                    "payday",
                    "days",
                }
                assert isinstance(saved["salary"], str)
                assert len(saved["salary"].split(".")[1]) == 2
        estimate = adult["estimate"]
        if estimate is not None:
            assert set(estimate) == {"count", "pays", "months", "year_total"}
            assert len(estimate["pays"]) == estimate["count"]
            assert [month["month"] for month in estimate["months"]] == list(
                range(1, 13)
            )
            for pay in estimate["pays"]:
                assert set(pay) == {"payday", "arrived", "full"}
                assert isinstance(pay["full"], str)
            for month in estimate["months"]:
                assert set(month) == {"month", "full"}
                assert isinstance(month["full"], str)
            assert set(estimate["year_total"]) == {"full"}
            assert isinstance(estimate["year_total"]["full"], str)
    return page


def test_f1_f2_f12_alberta_midnight_and_missing_rules(
    admin, clock, database_url_in_use
):
    alberta = ZoneInfo("America/Edmonton")
    clock(datetime(2026, 12, 31, 23, 59, tzinfo=alberta).astimezone(UTC))
    assert check_shape(admin.get(PAY))["year"] == 2026
    clock(datetime(2027, 1, 1, tzinfo=alberta).astimezone(UTC))
    assert check_shape(admin.get(PAY))["year"] == 2027
    clock(datetime(2027, 1, 8, tzinfo=alberta).astimezone(UTC))
    pays = check_shape(write(admin))["adults"][0]["estimate"]["pays"]
    assert pays[1]["payday"] == "2027-01-08"
    assert pays[1]["arrived"] and not pays[2]["arrived"]

    clock(datetime(2028, 1, 1, 7, tzinfo=UTC))
    page = check_shape(admin.get(PAY))
    assert page["year"] == 2028 and page["years"] == [2026, 2027, 2028]
    assert not page["has_rules"] and page["adults"][0]["estimate"] is None
    [household] = query(database_url_in_use, "SELECT id FROM household")
    for year in (2025, 2028):
        result = read_year(household["id"], year)
        assert result.rules is None and result.adults[0].result.state == "not_entered"
    for response in (
        write(admin, f"{PAY}/2028/owner"),
        remove(admin, f"{PAY}/2028/owner"),
    ):
        assert (response.status_code, response.json()) == (
            404,
            {"detail": "year_not_offered"},
        )
    assert len(query(database_url_in_use, "SELECT * FROM adult_pay")) == 1


def test_f3_f4_f5_f25_f26_f27_n3_n9_shared_page_shape(admin, database_url_in_use):
    initial = check_shape(admin.get(YEAR))["adults"]
    assert [(adult["name"], adult["pay"], adult["age_note"]) for adult in initial] == [
        (None, None, "unknown")
    ]
    other = added_adult(admin)
    other_path = f"{YEAR}/other-adult/{other}"
    old_path = f"{PAY}/2026/owner"
    assert check_shape(write(admin, old_path, NO_SALARY))["adults"][0]["pay"] == {
        "no_salary": True
    }
    assert check_shape(write(admin, other_path, NO_SALARY))["adults"][1]["pay"] == {
        "no_salary": True
    }

    for schedule, payday, days, count in [
        ("weekly", "2027-01-08", [], 53),
        ("two_weeks", "2027-01-08", [], 26),
        ("twice_a_month", None, [1, 31], 24),
        ("monthly", None, [31], 12),
    ]:
        body = {**WEEKLY, "schedule": schedule, "payday": payday, "days": days}
        for position, path in enumerate((OWNER, other_path)):
            adult = check_shape(write(admin, path, body))["adults"][position]
            assert adult["pay"]["schedule"] == schedule
            assert adult["estimate"]["count"] == count

    again = new_client(admin.app)
    signin(again)
    assert check_shape(again.get(YEAR)) == check_shape(admin.get(YEAR))
    assert (
        check_shape(write(again, body={**WEEKLY, "salary": "70000"}))["adults"][0][
            "pay"
        ]["salary"]
        == "70000.00"
    )
    for _ in range(2):
        owner, second = check_shape(remove(again))["adults"]
        assert owner["pay"] is None
        assert second["pay"]["salary"] == "65000.00"
    assert check_shape(admin.get(f"{PAY}/2026"))["adults"][0]["pay"] == {
        "no_salary": True
    }
    assert check_shape(remove(admin, other_path))["adults"][1]["pay"] is None
    assert len(query(database_url_in_use, "SELECT * FROM adult_pay")) == 1


@pytest.mark.parametrize(
    "birth_date,estimated",
    [
        ("2009-01-01", True),
        ("1958-01-01", True),
        ("2009-01-02", False),
        ("2009-12-31", False),
        ("1957-01-01", False),
        ("1957-12-31", False),
    ],
)
def test_f17_age_limits_do_not_erase_pay(admin, birth_date, estimated):
    profile = admin.put(
        PROFILE,
        json={"name": "Alex Example", "birth_date": birth_date},
        headers=session_headers(admin),
    )
    assert profile.status_code == 200
    adult = check_shape(write(admin))["adults"][0]
    assert adult["age_note"] == (None if estimated else "out_of_range")
    assert (adult["estimate"] is not None) == estimated
    assert adult["pay"]["salary"] == "65000.00"


def test_f24_n2_account_sharing_stops_at_the_household(admin, database_url_in_use):
    other = added_adult(admin)
    other_path = f"{YEAR}/other-adult/{other}"
    check_shape(write(admin, other_path))
    neighbour = neighbour_in_another_household(admin, database_url_in_use)
    add_member(admin, "sam")
    member = new_client(admin.app)
    assert local_signin(member, "sam").status_code == 200
    new_password = "another made-up password for tests"
    change_password(member, new_password)
    assert local_signin(member, "sam", new_password).status_code == 200
    assert check_shape(member.get(YEAR))["adults"][1]["pay"]["salary"] == "65000.00"
    assert check_shape(write(member, other_path, NO_SALARY))["adults"][1]["pay"] == {
        "no_salary": True
    }
    assert len(check_shape(neighbour.get(YEAR))["adults"]) == 1
    assert (
        write(neighbour, other_path).status_code,
        remove(neighbour, other_path).status_code,
    ) == (404, 200)
    assert check_shape(admin.get(YEAR))["adults"][1]["pay"] == {"no_salary": True}
    assert check_shape(remove(member, other_path))["adults"][1]["pay"] is None


def every_route(client, headers, year="2027"):
    paths = (f"{PAY}/{year}/owner", f"{PAY}/{year}/other-adult/{uuid4()}")
    return [
        client.get(f"{PAY}/{year}"),
        *(client.put(path, headers=headers, json=WEEKLY) for path in paths),
        *(client.delete(path, headers=headers) for path in paths),
    ]


@pytest.mark.parametrize("state", ["signed out", "expired", "disabled", "off"])
def test_n1_f31_all_routes_require_current_sign_in(
    admin, database_url_in_use, monkeypatch, state
):
    check_shape(write(admin))
    headers = session_headers(admin)
    before = query(database_url_in_use, "SELECT * FROM adult_pay")
    client = admin
    if state == "signed out":
        client = new_client(admin.app)
    elif state == "expired":
        query(
            database_url_in_use,
            """UPDATE auth_session SET created_at = now() - interval '1 hour',
            last_seen_at = now() - interval '31 minutes'""",
        )
    elif state == "disabled":
        query(database_url_in_use, "UPDATE app_user SET active = false")
    else:
        monkeypatch.setenv("AUTH_MODE", "disabled")
        client = new_client(create_app(f"{ORIGIN}{PREFIX}"))
    assert {
        r.status_code for r in [client.get(PAY), *every_route(client, headers)]
    } == {503 if state == "off" else 401}
    assert query(database_url_in_use, "SELECT * FROM adult_pay") == before


def test_n1_writes_need_csrf_and_origin(admin, database_url_in_use):
    check_shape(write(admin))
    headers = session_headers(admin)
    before = query(database_url_in_use, "SELECT * FROM adult_pay")
    for rejected in (
        {"Origin": ORIGIN},
        {**headers, "X-CSRF-Token": "wrong"},
        {**headers, "Origin": "https://another.example.test"},
    ):
        assert {r.status_code for r in every_route(admin, rejected)[1:]} == {403}
    assert query(database_url_in_use, "SELECT * FROM adult_pay") == before


def test_n3_f23_refusals_do_not_echo_or_change_pay(admin, database_url_in_use, caplog):
    check_shape(write(admin))
    before = query(database_url_in_use, "SELECT * FROM adult_pay")
    headers = session_headers(admin)
    for year in ("2027x", "02027", "202", "+2027", "２０２７", "٢٠٢٧"):
        for response in every_route(admin, headers, quote(year, safe="")):
            assert (response.status_code, response.json()) == (
                404,
                {"detail": "year_not_offered"},
            )
    bad = {**WEEKLY, "salary": "Sam Sample 7654321", "payday": "2027-02-30"}
    response = write(admin, body=bad)
    assert (response.status_code, response.json()) == (
        422,
        {"detail": "salary_invalid"},
    )
    assert all(
        value not in response.text + caplog.text
        for value in bad.values()
        if isinstance(value, str) and value != "weekly"
    )
    assert query(database_url_in_use, "SELECT * FROM adult_pay") == before


@pytest.mark.parametrize("path", ["owner", "other"])
def test_oversized_saves_are_refused_without_changing_pay(
    admin, database_url_in_use, path
):
    url = OWNER if path == "owner" else f"{YEAR}/other-adult/{added_adult(admin)}"
    check_shape(write(admin, url))
    before = query(database_url_in_use, "SELECT * FROM adult_pay")
    headers = {**session_headers(admin), "Content-Type": "application/json"}
    padded = '{"salary": "65000"' + " " * routes.MAX_BODY_BYTES + "}"
    for content in (padded.encode(), iter([b" "] * (routes.MAX_BODY_BYTES + 1))):
        response = admin.put(url, content=content, headers=headers)
        assert (response.status_code, response.json()) == (
            413,
            {"detail": "request_too_large"},
        )
    assert query(database_url_in_use, "SELECT * FROM adult_pay") == before
    at_limit = json.dumps(WEEKLY).ljust(routes.MAX_BODY_BYTES)
    assert admin.put(url, content=at_limit, headers=headers).status_code == 200


@pytest.mark.parametrize(
    ("chunks", "allowed"),
    [
        ([b"a" * 4000, b"b" * 96], True),
        ([b"a" * 4096, b"b"], False),
        ([b"a" * 4097], False),
    ],
)
def test_request_size_is_checked_before_each_chunk_is_kept(chunks, allowed):
    async def receive():
        part = chunks.pop(0)
        return {"type": "http.request", "body": part, "more_body": bool(chunks)}

    expected = b"".join(chunks)
    request = Request({"type": "http", "method": "PUT", "headers": []}, receive)
    if allowed:
        assert asyncio.run(routes.raw_body(request)) == expected
    else:
        with pytest.raises(HTTPException) as refused:
            asyncio.run(routes.raw_body(request))
        assert (refused.value.status_code, refused.value.detail) == (
            413,
            "request_too_large",
        )


def test_f30_f32_database_failures_never_look_empty(
    admin, database_url_in_use, caplog, capfd
):
    check_shape(write(admin))
    [household] = query(database_url_in_use, "SELECT id FROM household")
    before = query(database_url_in_use, "SELECT * FROM adult_pay")
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)

    query(database_url_in_use, "ALTER TABLE adult_pay RENAME TO unavailable_pay")
    body = {**WEEKLY, "salary": "76543.21", "payday": "2027-01-15"}
    responses = [write(client, body=body), remove(client), client.get(YEAR)]
    assert {response.status_code for response in responses} == {500}
    with pytest.raises(DatabaseError, match="UndefinedTable") as failed:
        write(admin, body=body)
    with pytest.raises(DatabaseError, match="UndefinedTable"):
        read_year(household["id"], 2027)
    captured = capfd.readouterr()
    output = "".join(response.text for response in responses)
    output += (
        caplog.text
        + captured.out
        + captured.err
        + "".join(traceback.format_exception(failed.value))
    )
    assert body["salary"] not in output and body["payday"] not in output
    query(database_url_in_use, "ALTER TABLE unavailable_pay RENAME TO adult_pay")
    assert query(database_url_in_use, "SELECT * FROM adult_pay") == before


def test_n7_pay_migration_preserves_profiles_accounts_and_sessions(
    admin, database_url_in_use
):
    config = Config(ROOT / "src/api/alembic.ini")
    command.downgrade(config, "007_second_adult")
    adult = added_adult(admin)
    assert (
        admin.put(
            PROFILE,
            json={"name": "Alex Example", "birth_date": "1985-06-15"},
            headers=session_headers(admin),
        ).status_code
        == 200
    )
    old_profile = admin.get(PROFILE).json()
    old_session = admin.cookies["wellspent_session"]
    old_users = query(
        database_url_in_use, "SELECT id, username, household_id, active FROM app_user"
    )
    command.upgrade(config, "head")

    assert admin.get(PROFILE).json() == old_profile
    assert admin.cookies["wellspent_session"] == old_session
    assert (
        query(
            database_url_in_use,
            "SELECT id, username, household_id, active FROM app_user",
        )
        == old_users
    )
    assert check_shape(admin.get(YEAR))["adults"][1]["id"] == adult
    assert (
        remove(admin, f"{PROFILE}/second-adult/{adult}").json()["second_adult"] is None
    )


def wait_for_blocked(url, pid, count=1):
    until = monotonic() + 10
    while monotonic() < until:
        rows = query(
            url,
            "SELECT query FROM pg_stat_activity WHERE %s = ANY(pg_blocking_pids(pid))",
            pid,
        )
        if len(rows) >= count:
            return [row["query"] for row in rows]
        sleep(0.02)
    pytest.fail("The expected requests did not wait on the transaction")


@pytest.mark.parametrize("other", [False, True])
def test_f27_concurrent_upserts_share_one_key(admin, database_url_in_use, other):
    adult = added_adult(admin) if other else None
    path = f"{YEAR}/other-adult/{adult}" if other else OWNER
    [household] = query(database_url_in_use, "SELECT id FROM household")
    headers = session_headers(admin)
    with ThreadPoolExecutor(max_workers=2) as pool:
        for _ in range(10):
            query(database_url_in_use, "DELETE FROM adult_pay")
            with psycopg.connect(database_url_in_use) as held:
                held.execute(
                    "INSERT INTO adult_pay (household_id, year, second_adult_id) VALUES (%s, 2027, %s)",
                    (household["id"], adult),
                )
                pending = [
                    pool.submit(
                        admin.put,
                        path,
                        headers=headers,
                        json={**WEEKLY, "salary": salary},
                    )
                    for salary in ("65000.01", "65000.02")
                ]
                statements = wait_for_blocked(
                    database_url_in_use, held.info.backend_pid, count=2
                )
                assert all(
                    "65000" not in statement and WEEKLY["payday"] not in statement
                    for statement in statements
                )
                held.rollback()
            assert [request.result(timeout=10).status_code for request in pending] == [
                200,
                200,
            ]
            [row] = query(database_url_in_use, "SELECT salary FROM adult_pay")
            assert str(row["salary"]) in {"65000.01", "65000.02"}


@pytest.mark.parametrize("commit", [True, False])
def test_f29_save_waits_for_other_adult_removal(admin, database_url_in_use, commit):
    adult = added_adult(admin)
    path = f"{YEAR}/other-adult/{adult}"
    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        psycopg.connect(database_url_in_use) as held,
    ):
        held.execute("DELETE FROM second_adult WHERE id = %s", (adult,))
        pending = pool.submit(write, admin, path)
        wait_for_blocked(database_url_in_use, held.info.backend_pid)
        if commit:
            held.commit()
        else:
            held.rollback()
        response = pending.result(timeout=10)
    if commit:
        assert (response.status_code, response.json()) == (
            404,
            {"detail": "other_adult_removed"},
        )
        replacement = added_adult(admin)
        assert replacement != adult
        assert write(admin, path).status_code == 404
        assert check_shape(admin.get(YEAR))["adults"][1]["pay"] is None
    else:
        assert check_shape(response)["adults"][1]["pay"]["salary"] == "65000.00"


def test_f29_profile_removal_keeps_pay_and_other_adult(admin, database_url_in_use):
    adult = added_adult(admin)
    [household] = query(database_url_in_use, "SELECT id FROM household")
    check_shape(write(admin, f"{PAY}/2026/owner", body=NO_SALARY))
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    path = f"{PROFILE}/second-adult/{adult}"
    with (
        ThreadPoolExecutor(max_workers=1) as pool,
        psycopg.connect(database_url_in_use) as held,
    ):
        held.execute(
            routes.SAVE_OTHER,
            (household["id"], adult, 2026, None, None, None, None, None),
        )
        pending = pool.submit(remove, client, path)
        wait_for_blocked(database_url_in_use, held.info.backend_pid)
        held.commit()
        assert pending.result(timeout=10).status_code == 500
    assert remove(client, path).status_code == 500
    owners_pay, others_pay = check_shape(admin.get(f"{PAY}/2026"))["adults"]
    assert owners_pay["pay"] == others_pay["pay"] == {"no_salary": True}
