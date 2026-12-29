"""Add, change and remove the second adult in the household's profile.

Test names start with the criteria they cover, from the second adult feature.
"""

import traceback
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier
from typing import Any
from uuid import UUID

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.features.household_profile.routes import (
    ADD_SECOND,
    CHANGE_SECOND,
    REMOVE_SECOND,
)
from app.features.household_profile.tests.test_routes import (
    ALEX,
    NOTHING,
    PROFILE,
    REFUSED_BODIES,
    SAM,
    SAVED_ALEX,
    UNREAL_BIRTH_DATES,
    as_row,
    holds_private_details,
    neighbour_in_another_household,
    save,
    saved_rows,
    waiting_statement,
)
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

SECOND = f"{PROFILE}/second-adult"
SAM_ID = "0b9f1c52-6d3e-4a87-9c14-2f5e8d7a6b30"
JORDAN_ID = "7c2d4e18-95ab-4f60-8e31-d6b0a9c3f572"
JORDAN = {"name": "Jordan Sample", "birth_date": "1990-04-20"}
SAVED_SAM = {"id": SAM_ID, **SAM, "age": 34}
BLANK = {"name": None, "birth_date": None}
JORDAN_PRIVATE = ("Jordan", "1990")

pytestmark = pytest.mark.usefixtures("clock")


@pytest.fixture
def failing_changes(admin: TestClient, database_url_in_use: str) -> None:
    """Make PostgreSQL refuse Jordan's details, with an error that holds the row."""
    query(
        database_url_in_use,
        "ALTER TABLE second_adult ADD CHECK (name <> 'Jordan Sample')",
    )


def add(client: TestClient, body: Any, adult_id: str = SAM_ID) -> Any:
    return client.post(
        SECOND, headers=session_headers(client), json={"id": adult_id, **body}
    )


def change(client: TestClient, body: Any, adult_id: str = SAM_ID) -> Any:
    return client.put(
        f"{SECOND}/{adult_id}", headers=session_headers(client), json=body
    )


def remove(client: TestClient, adult_id: str = SAM_ID) -> Any:
    return client.delete(f"{SECOND}/{adult_id}", headers=session_headers(client))


def member_of_the_same_household(admin: TestClient) -> TestClient:
    add_member(admin)
    member = new_client(admin.app)
    local_signin(member, "member")
    change_password(member, "another long passphrase for tests")
    local_signin(member, "member", "another long passphrase for tests")
    return member


def percent_encoded(text: str) -> str:
    return "".join(f"%{byte:02X}" for byte in text.encode())


def second_rows(database_url: str) -> list[dict[str, Any]]:
    return query(database_url, "SELECT id, name, birth_date FROM second_adult")


def as_second_row(sent: dict[str, str], adult_id: str = SAM_ID) -> dict[str, Any]:
    return {"id": UUID(adult_id), **as_row(sent)}


def holds_details(text: str) -> bool:
    return holds_private_details(text) or any(
        private in text for private in JORDAN_PRIVATE
    )


# Adding and changing


@pytest.mark.parametrize("first", [None, ALEX], ids=["nobody-saved", "first-saved"])
@pytest.mark.parametrize(
    "sent",
    [SAM, {**SAM, "name": None}, {**SAM, "birth_date": None}, BLANK],
    ids=["both", "no-name", "no-birth-date", "blank"],
)
def test_f1_second_adult_can_be_added_with_either_detail_blank(
    admin: TestClient, sent: dict[str, Any], first: dict[str, Any] | None
) -> None:
    if first:
        save(admin, first)
    added = add(admin, sent)
    assert added.status_code == 200
    age = 34 if sent["birth_date"] else None
    assert added.json() == {
        **(SAVED_ALEX if first else NOTHING),
        "second_adult": {"id": SAM_ID, **sent, "age": age},
    }
    assert admin.get(PROFILE).json() == added.json()


def test_f2_both_adults_are_the_same_after_signing_out_and_in(
    admin: TestClient,
) -> None:
    save(admin, ALEX)
    saved = add(admin, SAM).json()
    admin.post(f"{PREFIX}/api/auth/logout", headers=session_headers(admin))
    assert admin.get(PROFILE).status_code == 401
    signin(admin)
    assert admin.get(PROFILE).json() == saved
    assert saved == {**SAVED_ALEX, "second_adult": SAVED_SAM}


def test_f3_household_members_share_both_adults(
    admin: TestClient, database_url_in_use: str
) -> None:
    save(admin, ALEX)
    member = member_of_the_same_household(admin)

    assert member.get(PROFILE).json() == SAVED_ALEX
    assert add(member, SAM).status_code == 200
    assert admin.get(PROFILE).json() == {**SAVED_ALEX, "second_adult": SAVED_SAM}
    changed = change(member, JORDAN)
    assert changed.status_code == 200
    assert admin.get(PROFILE).json() == changed.json()
    assert second_rows(database_url_in_use) == [as_second_row(JORDAN)]

    removed = remove(member)
    assert removed.status_code == 200
    assert removed.json() == SAVED_ALEX
    assert admin.get(PROFILE).json() == SAVED_ALEX
    assert second_rows(database_url_in_use) == []


@pytest.mark.parametrize(
    "sent", [JORDAN, {**SAM, "name": None}, {**SAM, "birth_date": None}, BLANK]
)
def test_f4_changing_one_adult_keeps_the_other(
    admin: TestClient, database_url_in_use: str, sent: dict[str, Any]
) -> None:
    save(admin, ALEX)
    add(admin, SAM)

    assert change(admin, sent).status_code == 200
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]
    second = admin.get(PROFILE).json()["second_adult"]
    assert {key: second[key] for key in sent} == sent

    before = second_rows(database_url_in_use)
    answer = save(admin, sent)
    assert answer.status_code == 200
    assert answer.json()["second_adult"] == second
    assert {key: answer.json()[key] for key in sent} == sent
    assert second_rows(database_url_in_use) == before


def test_f7_second_age_changes_at_midnight_in_alberta(
    admin: TestClient, clock: Any
) -> None:
    clock(datetime(2027, 11, 3, 5, 59, tzinfo=UTC))
    assert add(admin, SAM).json()["second_adult"]["age"] == 34
    assert admin.get(PROFILE).json()["second_adult"]["age"] == 34
    clock(datetime(2027, 11, 3, 6, 0, tzinfo=UTC))
    assert admin.get(PROFILE).json()["second_adult"]["age"] == 35


# Refused details


def with_id(body: bytes) -> bytes:
    """The same body, as the add route takes it."""
    return body.replace(b'{"name"', b'{"id": "%s", "name"' % SAM_ID.encode(), 1)


def send(client: TestClient, route: str, body: bytes) -> Any:
    headers = {**session_headers(client), "Content-Type": "application/json"}
    if route == "add":
        return client.post(SECOND, headers=headers, content=with_id(body))
    return client.put(f"{SECOND}/{SAM_ID}", headers=headers, content=body)


@pytest.mark.parametrize("route", ["add", "change"])
@pytest.mark.parametrize(("body", "code"), REFUSED_BODIES)
def test_f6_n3_refusals_hold_only_a_code_and_change_nothing(
    admin: TestClient,
    database_url_in_use: str,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    body: bytes,
    code: str,
    route: str,
) -> None:
    caplog.set_level("DEBUG")
    save(admin, ALEX)
    if route == "change":
        add(admin, JORDAN)
    before = second_rows(database_url_in_use)
    refused = send(admin, route, body)
    assert refused.status_code == 422
    assert refused.json() == {"detail": code}
    assert refused.headers["Cache-Control"] == "no-store"
    assert second_rows(database_url_in_use) == before
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]
    captured = capfd.readouterr()
    assert not holds_details(captured.out + captured.err + caplog.text)


@pytest.mark.parametrize("value", UNREAL_BIRTH_DATES)
def test_f6_unreal_second_birth_date_saves_nothing(
    admin: TestClient, database_url_in_use: str, value: Any
) -> None:
    refused = add(admin, {**SAM, "birth_date": value})
    assert refused.status_code == 422
    assert refused.json() == {"detail": "birth_date_not_real"}
    assert second_rows(database_url_in_use) == []
    add(admin, SAM)
    refused = change(admin, {**JORDAN, "birth_date": value})
    assert refused.status_code == 422
    assert refused.json() == {"detail": "birth_date_not_real"}
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


BAD_IDS = [
    f" {SAM_ID}",
    f"{SAM_ID} ",
    f"{SAM_ID}\n",
    f"{{{SAM_ID}}}",
    f"{SAM_ID}Jordan",
    f"Jordan{SAM_ID}",
    f"urn:uuid:{SAM_ID}",
    SAM_ID.upper(),
    SAM_ID.replace("-", ""),
    "Jordan Sample 1990-04-20",
    # The first digit is Arabic-Indic.
    f"٠{SAM_ID[1:]}",
]


@pytest.mark.parametrize("bad_id", [*BAD_IDS, "", None, 7, [SAM_ID]])
def test_n3_add_refuses_a_bad_id_with_only_a_code(
    admin: TestClient, database_url_in_use: str, bad_id: Any
) -> None:
    refused = add(admin, SAM, bad_id)
    assert refused.status_code == 422
    assert refused.json() == {"detail": "invalid_request"}
    assert refused.headers["Cache-Control"] == "no-store"
    assert second_rows(database_url_in_use) == []


@pytest.mark.parametrize("bad_id", BAD_IDS)
def test_n3_change_refuses_a_bad_id_with_only_a_code(
    admin: TestClient, database_url_in_use: str, bad_id: str
) -> None:
    add(admin, SAM)
    refused = change(admin, JORDAN, percent_encoded(bad_id))
    assert refused.status_code == 422
    assert refused.json() == {"detail": "invalid_request"}
    assert refused.headers["Cache-Control"] == "no-store"
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


@pytest.mark.parametrize("bad_id", BAD_IDS)
def test_n3_remove_refuses_a_bad_id_with_only_a_code(
    admin: TestClient, database_url_in_use: str, bad_id: str
) -> None:
    add(admin, SAM)
    refused = remove(admin, percent_encoded(bad_id))
    assert refused.status_code == 422
    assert refused.json() == {"detail": "invalid_request"}
    assert refused.headers["Cache-Control"] == "no-store"
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


def test_n3_add_needs_an_id(admin: TestClient, database_url_in_use: str) -> None:
    refused = admin.post(SECOND, headers=session_headers(admin), json=SAM)
    assert (refused.status_code, refused.json()) == (422, {"detail": "invalid_request"})
    assert second_rows(database_url_in_use) == []


# Only two adults


def test_f11_a_third_adult_is_refused(
    admin: TestClient, database_url_in_use: str
) -> None:
    add(admin, SAM)
    refused = add(admin, JORDAN, JORDAN_ID)
    assert refused.status_code == 409
    assert refused.json() == {"detail": "second_adult_exists"}
    assert refused.headers["Cache-Control"] == "no-store"
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


@pytest.mark.parametrize("added", [False, True])
def test_f11_changing_someone_else_never_adds_them(
    admin: TestClient, database_url_in_use: str, added: bool
) -> None:
    if added:
        add(admin, SAM)
    before = second_rows(database_url_in_use)
    refused = change(admin, JORDAN, JORDAN_ID)
    assert refused.status_code == 404
    assert refused.json() == {"detail": "second_adult_not_found"}
    assert refused.headers["Cache-Control"] == "no-store"
    assert second_rows(database_url_in_use) == before


def test_f15_the_same_add_sent_twice_makes_one_adult(
    admin: TestClient, database_url_in_use: str
) -> None:
    assert add(admin, SAM).status_code == 200
    again = add(admin, SAM)
    assert again.status_code == 200
    assert again.json() == {**NOTHING, "second_adult": SAVED_SAM}
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


def test_f12_n3_second_add_waits_and_is_then_refused(
    admin: TestClient, database_url_in_use: str
) -> None:
    [household] = query(database_url_in_use, "SELECT id FROM household")
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        psycopg.connect(database_url_in_use) as first,
    ):
        first.execute(ADD_SECOND, (household["id"], UUID(SAM_ID), *SAM.values()))
        second = executor.submit(add, admin, JORDAN, JORDAN_ID)
        statement = waiting_statement(database_url_in_use, first.info.backend_pid)
        assert not second.done()
        first.commit()
        refused = second.result(timeout=30)
    assert refused.status_code == 409
    assert refused.json() == {"detail": "second_adult_exists"}
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]
    # PostgreSQL logs this text when a save fails, so it can't hold the details.
    assert statement.startswith("INSERT INTO second_adult")
    assert not holds_details(statement)


def test_n3_waiting_change_does_not_show_the_details(
    admin: TestClient, database_url_in_use: str
) -> None:
    add(admin, SAM)
    [household] = query(database_url_in_use, "SELECT id FROM household")
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        psycopg.connect(database_url_in_use) as first,
    ):
        first.execute(CHANGE_SECOND, (*ALEX.values(), household["id"], UUID(SAM_ID)))
        second = executor.submit(change, admin, JORDAN)
        statement = waiting_statement(database_url_in_use, first.info.backend_pid)
        first.commit()
        assert second.result(timeout=30).status_code == 200
    assert second_rows(database_url_in_use) == [as_second_row(JORDAN)]
    assert statement.startswith("UPDATE second_adult")
    assert not holds_details(statement)


def test_f12_two_adds_together_make_one_second_adult(
    admin: TestClient, database_url_in_use: str
) -> None:
    other = new_client(admin.app)
    local_signin(other, "admin")
    adds = {
        SAM_ID: (admin, SAM, session_headers(admin)),
        JORDAN_ID: (other, JORDAN, session_headers(other)),
    }
    with ThreadPoolExecutor(max_workers=2) as executor:
        for _ in range(10):
            query(database_url_in_use, "DELETE FROM second_adult")
            ready = Barrier(2, timeout=30)

            def add_together(adult_id: str, ready: Barrier = ready) -> int:
                client, body, headers = adds[adult_id]
                ready.wait()
                sent = {"id": adult_id, **body}
                return client.post(SECOND, headers=headers, json=sent).status_code

            codes = dict(zip(adds, executor.map(add_together, adds), strict=True))
            assert sorted(codes.values()) == [200, 409]
            [added] = [adult_id for adult_id, code in codes.items() if code == 200]
            assert second_rows(database_url_in_use) == [
                as_second_row(adds[added][1], added)
            ]


# Removing


@pytest.mark.parametrize("first", [None, ALEX], ids=["nobody-saved", "first-saved"])
def test_f14_f15_removing_deletes_only_the_second_adult_and_can_be_repeated(
    admin: TestClient, database_url_in_use: str, first: dict[str, Any] | None
) -> None:
    if first:
        save(admin, first)
    before = saved_rows(database_url_in_use)
    add(admin, SAM)
    for _ in range(2):
        removed = remove(admin)
        assert removed.status_code == 200
        assert removed.json() == (SAVED_ALEX if first else NOTHING)
        assert second_rows(database_url_in_use) == []
        assert saved_rows(database_url_in_use) == before


@pytest.mark.parametrize(
    "sent", [JORDAN, {**ALEX, "name": None}, {**ALEX, "birth_date": None}, BLANK]
)
def test_f4_first_adult_can_be_changed_after_a_removal(
    admin: TestClient, database_url_in_use: str, sent: dict[str, Any]
) -> None:
    save(admin, ALEX)
    add(admin, SAM)
    remove(admin)
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]
    answer = save(admin, sent)
    assert answer.status_code == 200
    assert {key: answer.json()[key] for key in sent} == sent
    assert answer.json()["second_adult"] is None


def test_f16_changing_a_removed_adult_does_not_bring_them_back(
    admin: TestClient, database_url_in_use: str
) -> None:
    add(admin, SAM)
    remove(admin)
    refused = change(admin, SAM)
    assert refused.status_code == 404
    assert refused.json() == {"detail": "second_adult_not_found"}
    assert second_rows(database_url_in_use) == []


def test_f16_an_old_id_leaves_someone_added_since_alone(
    admin: TestClient, database_url_in_use: str
) -> None:
    add(admin, SAM)
    remove(admin)
    added = add(admin, JORDAN, JORDAN_ID).json()
    assert change(admin, SAM, SAM_ID).status_code == 404
    assert second_rows(database_url_in_use) == [as_second_row(JORDAN, JORDAN_ID)]
    removed = remove(admin, SAM_ID)
    assert removed.status_code == 200
    assert removed.json() == added
    assert second_rows(database_url_in_use) == [as_second_row(JORDAN, JORDAN_ID)]


def test_f16_change_that_waits_for_a_removal_does_not_bring_them_back(
    admin: TestClient, database_url_in_use: str
) -> None:
    add(admin, SAM)
    [household] = query(database_url_in_use, "SELECT id FROM household")
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        psycopg.connect(database_url_in_use) as first,
    ):
        first.execute(REMOVE_SECOND, (household["id"], UUID(SAM_ID)))
        second = executor.submit(change, admin, JORDAN)
        waiting_statement(database_url_in_use, first.info.backend_pid)
        assert not second.done()
        first.commit()
        refused = second.result(timeout=30)
    assert refused.status_code == 404
    assert refused.json() == {"detail": "second_adult_not_found"}
    assert second_rows(database_url_in_use) == []


def test_an_add_tried_again_after_a_removal_adds_them_once(
    admin: TestClient, database_url_in_use: str
) -> None:
    member = member_of_the_same_household(admin)
    add(admin, SAM)
    remove(member)
    assert add(admin, SAM).status_code == 200
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]

    remove(member)
    add(member, JORDAN, JORDAN_ID)
    refused = add(admin, SAM)
    assert refused.status_code == 409
    assert refused.json() == {"detail": "second_adult_exists"}
    assert second_rows(database_url_in_use) == [as_second_row(JORDAN, JORDAN_ID)]


@pytest.mark.parametrize("ending", ["continues", "is canceled"])
def test_n3_waiting_removal_does_not_show_the_details(
    admin: TestClient,
    database_url_in_use: str,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    ending: str,
) -> None:
    caplog.set_level("DEBUG")
    save(admin, ALEX)
    add(admin, SAM)
    [household] = query(database_url_in_use, "SELECT id FROM household")
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    with (
        ThreadPoolExecutor(max_workers=1) as executor,
        psycopg.connect(database_url_in_use) as first,
    ):
        first.execute(CHANGE_SECOND, (*JORDAN.values(), household["id"], UUID(SAM_ID)))
        second = executor.submit(remove, client)
        statement = waiting_statement(database_url_in_use, first.info.backend_pid)
        if ending == "is canceled":
            query(
                database_url_in_use,
                """SELECT pg_cancel_backend(pid) FROM pg_stat_activity
                   WHERE %s = ANY(pg_blocking_pids(pid))""",
                first.info.backend_pid,
            )
            assert second.result(timeout=30).status_code == 500
        first.commit()
        answer = second.result(timeout=30)
    assert statement.startswith("DELETE FROM second_adult")
    captured = capfd.readouterr()
    assert not holds_details(statement + captured.out + captured.err + caplog.text)
    if ending == "is canceled":
        assert not holds_details(answer.text)
        assert second_rows(database_url_in_use) == [as_second_row(JORDAN)]
    else:
        assert (answer.status_code, answer.json()) == (200, SAVED_ALEX)
        assert second_rows(database_url_in_use) == []


def test_f15_n3_removal_the_database_fails_changes_nothing(
    admin: TestClient,
    database_url_in_use: str,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level("DEBUG")
    save(admin, ALEX)
    add(admin, SAM)
    # Make PostgreSQL refuse to delete Sam, with an error that holds the details.
    query(
        database_url_in_use,
        """CREATE FUNCTION refuse() RETURNS trigger LANGUAGE plpgsql AS $$
           BEGIN RAISE EXCEPTION 'Kept %%', OLD; END $$""",
    )
    query(
        database_url_in_use,
        """CREATE TRIGGER refuse BEFORE DELETE ON second_adult
           FOR EACH ROW EXECUTE FUNCTION refuse()""",
    )
    # This client answers as the server does, instead of raising the error.
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    failed = remove(client)
    assert failed.status_code == 500
    assert not holds_details(failed.text)
    # This one raises the same error that the server logs.
    with pytest.raises(DatabaseError) as failure:
        remove(admin)
    logged = "".join(traceback.format_exception(failure.value))
    assert "RaiseException (P0001)" in logged
    captured = capfd.readouterr()
    assert not holds_details(logged + captured.out + captured.err + caplog.text)
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


# Failed changes


@pytest.mark.parametrize("route", ["add", "change"])
def test_f15_n3_change_the_database_fails_changes_nothing(
    admin: TestClient,
    database_url_in_use: str,
    failing_changes: None,
    capfd: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    route: str,
) -> None:
    caplog.set_level("DEBUG")
    save(admin, ALEX)
    if route == "change":
        add(admin, SAM)
    before = second_rows(database_url_in_use)
    fail = add if route == "add" else change
    # This client answers as the server does, instead of raising the error.
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    failed = fail(client, JORDAN)
    assert failed.status_code == 500
    assert not holds_details(failed.text)
    # This one raises the same error that the server logs.
    with pytest.raises(DatabaseError) as failure:
        fail(admin, JORDAN)
    logged = "".join(traceback.format_exception(failure.value))
    assert "CheckViolation (23514)" in logged
    captured = capfd.readouterr()
    assert not holds_details(logged + captured.out + captured.err + caplog.text)
    assert second_rows(database_url_in_use) == before
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


# What an answer holds


def test_n3_answers_hold_only_the_listed_fields_and_are_not_cached(
    admin: TestClient,
) -> None:
    for answer in (
        save(admin, ALEX),
        add(admin, SAM),
        change(admin, JORDAN),
        admin.get(PROFILE),
    ):
        assert answer.status_code == 200
        assert answer.headers["Cache-Control"] == "no-store"
        assert set(answer.json()) == {"name", "birth_date", "age", "second_adult"}
    second = admin.get(PROFILE).json()["second_adult"]
    assert set(second) == {"id", "name", "birth_date", "age"}

    # One removal leaves Jordan there, and the next removes them.
    for adult_id, left in ((JORDAN_ID, second), (SAM_ID, None)):
        removed = remove(admin, adult_id)
        assert removed.status_code == 200
        assert removed.headers["Cache-Control"] == "no-store"
        assert set(removed.json()) == {"name", "birth_date", "age", "second_adult"}
        assert removed.json()["second_adult"] == left


# Who can use it

Call = Callable[[TestClient, dict[str, str]], Any]
CHANGES: dict[str, Call] = {
    "save": lambda client, headers: client.put(PROFILE, headers=headers, json=JORDAN),
    "add": lambda client, headers: client.post(
        SECOND, headers=headers, json={"id": JORDAN_ID, **JORDAN}
    ),
    "add again": lambda client, headers: client.post(
        SECOND, headers=headers, json={"id": SAM_ID, **JORDAN}
    ),
    "change": lambda client, headers: client.put(
        f"{SECOND}/{SAM_ID}", headers=headers, json=JORDAN
    ),
    "remove": lambda client, headers: client.delete(
        f"{SECOND}/{SAM_ID}", headers=headers
    ),
}
ROUTES: dict[str, Call] = {
    "read": lambda client, headers: client.get(PROFILE, headers=headers),
    **CHANGES,
}


@pytest.mark.parametrize("problem", ["signed out", "expired", "disabled"])
def test_n1_both_adults_need_a_current_session(
    admin: TestClient, database_url_in_use: str, problem: str
) -> None:
    save(admin, ALEX)
    add(admin, SAM)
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
    for call in ROUTES.values():
        answer = call(admin, headers)
        assert answer.status_code == 401
        assert not holds_details(answer.text)
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


@pytest.mark.parametrize("wrong", ["no token", "wrong token", "another site"])
def test_n1_changes_need_the_csrf_token_and_this_site(
    admin: TestClient, database_url_in_use: str, wrong: str
) -> None:
    save(admin, ALEX)
    add(admin, SAM)
    headers = session_headers(admin)
    if wrong == "no token":
        del headers["X-CSRF-Token"]
    elif wrong == "wrong token":
        headers["X-CSRF-Token"] = "wrong"
    else:
        headers["Origin"] = "https://elsewhere.example.test"
    for call in CHANGES.values():
        assert call(admin, headers).status_code == 403
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]


def test_n1_nobody_can_use_either_adult_while_sign_in_is_off(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH_MODE", "disabled")
    client = TestClient(create_app(f"{ORIGIN}{PREFIX}"), base_url=ORIGIN)
    for call in ROUTES.values():
        assert call(client, {"Origin": ORIGIN}).status_code == 503


def test_n2_other_households_are_kept_apart(
    admin: TestClient, database_url_in_use: str
) -> None:
    save(admin, ALEX)
    mine = add(admin, SAM).json()
    neighbour = neighbour_in_another_household(admin, database_url_in_use)
    assert neighbour.get(PROFILE).json() == NOTHING

    # Using the other household's id changes nothing there.
    assert change(neighbour, JORDAN, SAM_ID).status_code == 404
    assert admin.get(PROFILE).json() == mine
    theirs = add(neighbour, JORDAN, SAM_ID)
    assert theirs.status_code == 200
    assert theirs.json() == {
        **NOTHING,
        "second_adult": {"id": SAM_ID, **JORDAN, "age": 37},
    }
    assert neighbour.get(PROFILE).json() == theirs.json()
    assert admin.get(PROFILE).json() == mine

    # Both now use the same id, so only the session can tell them apart.
    changed = change(neighbour, BLANK, SAM_ID)
    assert changed.status_code == 200
    assert admin.get(PROFILE).json() == mine
    assert change(admin, ALEX).status_code == 200
    assert neighbour.get(PROFILE).json() == changed.json()


def test_n2_a_removal_never_reaches_another_household(
    admin: TestClient, database_url_in_use: str
) -> None:
    save(admin, ALEX)
    mine = add(admin, SAM).json()
    neighbour = neighbour_in_another_household(admin, database_url_in_use)

    # Nobody is there to remove, then someone with another id, then with the same id.
    removed = remove(neighbour, SAM_ID)
    assert (removed.status_code, removed.json()) == (200, NOTHING)
    theirs = add(neighbour, JORDAN, JORDAN_ID).json()
    removed = remove(neighbour, SAM_ID)
    assert (removed.status_code, removed.json()) == (200, theirs)
    assert admin.get(PROFILE).json() == mine
    remove(neighbour, JORDAN_ID)
    add(neighbour, JORDAN, SAM_ID)
    removed = remove(neighbour, SAM_ID)
    assert (removed.status_code, removed.json()) == (200, NOTHING)
    assert admin.get(PROFILE).json() == mine
    assert second_rows(database_url_in_use) == [as_second_row(SAM)]
    assert saved_rows(database_url_in_use) == [as_row(ALEX)]


# Updating


def test_n7_profile_and_sessions_from_before_the_second_adult_still_work(
    admin: TestClient, database_url_in_use: str
) -> None:
    config = Config(ROOT / "src/api/alembic.ini")
    command.downgrade(config, "006_profile_opened")
    # The version before this one saved the first adult like this.
    query(
        database_url_in_use,
        """INSERT INTO household_profile (household_id, name, birth_date)
           SELECT id, %s, %s FROM household""",
        *ALEX.values(),
    )
    command.upgrade(config, "head")

    signed_in_later = new_client(admin.app)
    assert local_signin(signed_in_later, "admin").status_code == 200
    for client in (admin, signed_in_later):
        assert client.get(PROFILE).json() == SAVED_ALEX
