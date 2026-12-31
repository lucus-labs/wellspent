import asyncio
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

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
from app.features.pay.tests.test_routes import added_adult
from app.features.spending import pay_month, routes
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
SPENDING = f"{PREFIX}/api/spending"
MONTH = f"{SPENDING}/2027-07"
NAMES = [
    "Housing",
    "Food",
    "Transportation",
    "Household costs",
    "Clothing",
    "Health",
    "Personal care",
    "Recreation",
    "Other",
]


@pytest.fixture(autouse=True)
def july_2027(clock):
    """Every test here runs at noon in Alberta on July 1, 2027."""


def opened(client):
    response = client.post(f"{SPENDING}/open", headers=session_headers(client))
    return check_shape(response)


def check_shape(response):
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    page = response.json()
    assert set(page) == {
        "month",
        "month_over",
        "adults",
        "pay_error",
        "arrived_total",
        "left",
        "not_shown",
        "categories",
    }
    for reason in page["not_shown"]:
        assert set(reason) == {"reason", "role"}
        assert page["left"] is None
    assert isinstance(page["month_over"], bool)
    if page["left"] is not None:
        assert set(page["left"]) == {"amount", "over"}
        assert len(page["left"]["amount"].split(".")[1]) == 2
        assert not page["left"]["amount"].startswith("-")
    if page["pay_error"]:
        assert page["adults"] is None and page["arrived_total"] is None
    else:
        assert len(page["arrived_total"].split(".")[1]) == 2
        for adult in page["adults"]:
            assert set(adult) == {"role", "name", "state", "pays"}
            for pay in adult["pays"]:
                assert set(pay) == {"payday", "arrived", "amount"}
    for category in page["categories"]:
        assert set(category) == {"id", "name", "total"}
        if category["total"] is not None:
            assert set(category["total"]) == {"amount", "description"}
            assert len(category["total"]["amount"].split(".")[1]) == 2
    return page


def category(page, name):
    [found] = [item for item in page["categories"] if item["name"] == name]
    return found


def save(client, category_id, amount="1,150.00", description=None, month=MONTH):
    return client.put(
        f"{month}/totals/{category_id}",
        json={"amount": amount, "description": description},
        headers=session_headers(client),
    )


def raw_save(client, category_id, content, month=MONTH):
    headers = {**session_headers(client), "Content-Type": "application/json"}
    return client.put(f"{month}/totals/{category_id}", content=content, headers=headers)


def rows(database_url, table):
    return query(database_url, f"SELECT * FROM {table} ORDER BY ctid")


def test_e1_first_open_adds_the_nine_categories_once(admin, database_url_in_use):
    profile = admin.get(f"{PREFIX}/api/household-profile").json()
    before = query(database_url_in_use, "SELECT * FROM household")
    page = opened(admin)
    assert page["month"] == "2027-07"
    assert [item["name"] for item in page["categories"]] == NAMES
    assert all(item["total"] is None for item in page["categories"])
    for _ in range(2):
        assert opened(admin) == page
    assert check_shape(admin.get(MONTH)) == page
    assert len(rows(database_url_in_use, "spending_category")) == 9
    assert len(rows(database_url_in_use, "spending_setup")) == 1
    assert admin.get(f"{PREFIX}/api/household-profile").json() == profile
    assert query(database_url_in_use, "SELECT * FROM household") == before


def test_e1_reading_before_opening_shows_no_categories(admin):
    assert check_shape(admin.get(MONTH))["categories"] == []


def test_e1_two_opens_at_once_add_one_set(admin, database_url_in_use):
    headers = session_headers(admin)

    def post(_):
        return admin.post(f"{SPENDING}/open", headers=headers).status_code

    with ThreadPoolExecutor(4) as pool:
        assert set(pool.map(post, range(8))) == {200}
    assert len(rows(database_url_in_use, "spending_category")) == 9


def test_e2_save_replace_zero_and_reload(admin, database_url_in_use):
    food = category(opened(admin), "Food")["id"]
    page = check_shape(save(admin, food, "$1,150.00", "Includes a birthday dinner"))
    assert category(page, "Food")["total"] == {
        "amount": "1150.00",
        "description": "Includes a birthday dinner",
    }
    assert category(page, "Housing")["total"] is None
    assert check_shape(admin.get(MONTH)) == page

    page = check_shape(save(admin, food, "1200"))
    assert category(page, "Food")["total"] == {"amount": "1200.00", "description": None}
    assert len(rows(database_url_in_use, "spending_total")) == 1

    page = check_shape(save(admin, food, "0", "  "))
    assert category(page, "Food")["total"] == {"amount": "0.00", "description": None}
    assert [row["amount"] for row in rows(database_url_in_use, "spending_total")] == [0]


def test_e2_later_months_are_404_and_earlier_ones_open(admin, clock):
    food = category(opened(admin), "Food")["id"]
    for path in (f"{SPENDING}/2027-08", f"{SPENDING}/2028-01", f"{SPENDING}/9999-12"):
        assert admin.get(path).status_code == 404
        assert save(admin, food, month=path).status_code == 404
    for path in (f"{SPENDING}/2027-06", f"{SPENDING}/2026-07", f"{SPENDING}/2000-01"):
        assert check_shape(admin.get(path))["month"] == path.rsplit("/", 1)[1]
    # 6 pm on 31 July in Alberta is already 1 August in UTC.
    clock(datetime(2027, 8, 1, 0, 30, tzinfo=UTC))
    assert check_shape(admin.get(MONTH))["month"] == "2027-07"
    assert admin.get(f"{SPENDING}/2027-08").status_code == 404
    clock(datetime(2027, 8, 1, 6, 30, tzinfo=UTC))
    assert check_shape(admin.get(f"{SPENDING}/2027-08"))["month"] == "2027-08"
    page = opened(admin)
    assert page["month"] == "2027-08"
    assert category(page, "Food")["total"] is None


@pytest.mark.parametrize(
    ("now", "newest", "later"),
    [
        (datetime(2026, 12, 29, 18, 0, tzinfo=UTC), "2026-12", "2027-01"),
        (datetime(2027, 1, 1, 18, 0, tzinfo=UTC), "2027-01", "2027-02"),
    ],
)
def test_e1_range_runs_from_2000_01_to_the_current_month(
    admin, clock, now, newest, later
):
    clock(now)
    assert opened(admin)["month"] == newest
    for month in ("2000-01", "2026-11", newest):
        assert check_shape(admin.get(f"{SPENDING}/{month}"))["month"] == month
    for month in (
        "1999-12",
        "0000-01",
        "0001-01",
        "2026-13",
        "2026-1",
        "2026-11x",
        later,
    ):
        assert admin.get(f"{SPENDING}/{month}").status_code == 404


def test_e2_a_save_changes_only_its_own_month(admin, clock, database_url_in_use):
    clock(datetime(2026, 12, 29, 18, 0, tzinfo=UTC))
    page = opened(admin)
    housing = category(page, "Housing")["id"]
    december = f"{SPENDING}/2026-12"
    november = f"{SPENDING}/2026-11"
    save(admin, housing, "2,400.00", month=december)
    nothing = check_shape(admin.get(november))
    assert [item["name"] for item in nothing["categories"]] == NAMES
    assert all(item["total"] is None for item in nothing["categories"])
    page = check_shape(save(admin, housing, "2,100.00", month=november))
    assert category(page, "Housing")["total"]["amount"] == "2100.00"
    page = check_shape(admin.get(december))
    assert category(page, "Housing")["total"]["amount"] == "2400.00"
    assert len(rows(database_url_in_use, "spending_total")) == 2


def test_e4_opening_an_earlier_month_saves_nothing(admin, clock, database_url_in_use):
    clock(datetime(2026, 12, 29, 18, 0, tzinfo=UTC))
    opened(admin)
    before = (
        rows(database_url_in_use, "spending_category"),
        rows(database_url_in_use, "spending_setup"),
    )
    for month in ("2026-11", "2000-01"):
        page = check_shape(admin.get(f"{SPENDING}/{month}"))
        assert [item["name"] for item in page["categories"]] == NAMES
        assert all(item["total"] is None for item in page["categories"])
    assert rows(database_url_in_use, "spending_total") == []
    assert (
        rows(database_url_in_use, "spending_category"),
        rows(database_url_in_use, "spending_setup"),
    ) == before


def test_e4_a_month_never_opened_adds_no_categories(admin, clock, database_url_in_use):
    clock(datetime(2026, 12, 29, 18, 0, tzinfo=UTC))
    assert check_shape(admin.get(f"{SPENDING}/2026-11"))["categories"] == []
    assert rows(database_url_in_use, "spending_category") == []
    assert rows(database_url_in_use, "spending_setup") == []


def test_e4_an_earlier_month_stays_in_its_own_household(
    admin, clock, database_url_in_use
):
    clock(datetime(2026, 12, 29, 18, 0, tzinfo=UTC))
    food = category(opened(admin), "Food")["id"]
    save(admin, food, "9.00", month=f"{SPENDING}/2026-11")
    other = neighbour_in_another_household(admin, database_url_in_use)
    page = check_shape(other.get(f"{SPENDING}/2026-11"))
    assert page["categories"] == []
    assert save(other, food, month=f"{SPENDING}/2026-11").status_code == 404


@pytest.mark.parametrize(
    "month",
    [
        "2027-7",
        "2027-07-01",
        "2027-13",
        "2027-00",
        "02027-07",
        "2027-07x",
        "2026-1",
        "1999-12",
        "２０２６-１１",
        "２０２７-０７",
        "٢٠٢٧-٠٧",
        "+2027-07",
        "2027%2D07%0A",
    ],
)
def test_e2_unreadable_months_are_404(admin, month):
    food = category(opened(admin), "Food")["id"]
    path = f"{SPENDING}/{month}"
    assert admin.get(path).status_code == 404
    assert save(admin, food, month=path).status_code == 404


@pytest.mark.parametrize(
    ("amount", "code"),
    [
        ("", "amount_missing"),
        ("   ", "amount_missing"),
        ("\n", "amount_missing"),
        ("\u00a0", "amount_missing"),
        (" 5", "amount_invalid"),
        ("5 ", "amount_invalid"),
        ("\n5", "amount_invalid"),
        ("5\n", "amount_invalid"),
        ("1 5", "amount_invalid"),
        ("\u00a05", "amount_invalid"),
        ("5\u00a0", "amount_invalid"),
        ("1\u00a05", "amount_invalid"),
        (" $5", "amount_invalid"),
        ("$ 5", "amount_invalid"),
        ("12.345", "amount_invalid"),
        ("-5", "amount_invalid"),
        ("1,000,000.00", "amount_invalid"),
        ("1000000", "amount_invalid"),
        ("12abc", "amount_invalid"),
        ("1,00", "amount_invalid"),
        ("12,34", "amount_invalid"),
        ("1e3", "amount_invalid"),
        ("NaN", "amount_invalid"),
        ("$$5", "amount_invalid"),
        ("٣", "amount_invalid"),
        ("5.", "amount_invalid"),
        ("1" * 30, "amount_invalid"),
    ],
)
def test_e3_refused_amounts_change_nothing_and_are_not_repeated(
    admin, database_url_in_use, caplog, amount, code
):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "10.00"))
    before = rows(database_url_in_use, "spending_total")
    response = save(admin, food, amount, "Sam Sample 7654321")
    assert (response.status_code, response.json()) == (422, {"detail": code})
    for private in (amount, "Sam Sample"):
        assert not amount.strip() or private not in response.text + caplog.text
    assert rows(database_url_in_use, "spending_total") == before


@pytest.mark.parametrize("amount", ["999999.99", "$999,999.99", "0.5", ".5", "0.00"])
def test_e3_the_largest_amount_and_short_decimals_are_accepted(admin, amount):
    food = category(opened(admin), "Food")["id"]
    assert save(admin, food, amount).status_code == 200


def test_e3_amounts_are_never_rounded(admin):
    food = category(opened(admin), "Food")["id"]
    page = check_shape(save(admin, food, "999999.99"))
    assert category(page, "Food")["total"]["amount"] == "999999.99"
    assert save(admin, food, "999999.999").status_code == 422
    assert category(check_shape(admin.get(MONTH)), "Food")["total"]["amount"] == (
        "999999.99"
    )


def test_e3_descriptions(admin, database_url_in_use):
    food = category(opened(admin), "Food")["id"]
    assert save(admin, food, "1", "é" * 200).status_code == 200
    for text, code in (
        ("x" * 201, "description_too_long"),
        ("two\nlines", "description_not_accepted"),
    ):
        response = save(admin, food, "2", text)
        assert (response.status_code, response.json()) == (422, {"detail": code})
    # A lone surrogate can only arrive as an escape in the JSON text.
    response = raw_save(admin, food, b'{"amount": "2", "description": "\\ud800"}')
    assert (response.status_code, response.json()) == (
        422,
        {"detail": "description_not_accepted"},
    )
    [row] = rows(database_url_in_use, "spending_total")
    assert row["description"] == "é" * 200


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"not json",
        b"[]",
        b"null",
        b'{"amount": "1"}',
        b'{"description": null}',
        b'{"amount": "1", "description": null, "extra": 1}',
        b'{"amount": "1", "amount": "2", "description": null}',
        b'{"amount": "1", "description": null, "description": "x"}',
        b'{"amount": 1, "description": null}',
        b'{"amount": 1.5, "description": null}',
        b'{"amount": NaN, "description": null}',
        b'{"amount": null, "description": null}',
        b'{"amount": "1", "description": 5}',
        b'{"amount": "1", "description": ["x"]}',
        b"[" * 3000,
    ],
)
def test_e3_malformed_bodies_are_422_without_saving(
    admin, database_url_in_use, content
):
    food = category(opened(admin), "Food")["id"]
    response = raw_save(admin, food, content)
    assert (response.status_code, response.json()) == (
        422,
        {"detail": "invalid_request"},
    )
    assert rows(database_url_in_use, "spending_total") == []


def test_e3_a_malformed_id_is_refused_and_an_unknown_id_is_404(
    admin, database_url_in_use
):
    opened(admin)
    assert save(admin, "not-an-id").status_code == 422
    assert save(admin, "{" + str(uuid4()) + "}").status_code == 422
    assert save(admin, uuid4()).status_code == 404
    assert rows(database_url_in_use, "spending_total") == []


def test_oversized_saves_are_refused_without_changing_totals(
    admin, database_url_in_use
):
    food = category(opened(admin), "Food")["id"]
    padded = '{"amount": "1"' + " " * routes.MAX_BODY_BYTES + "}"
    for content in (padded.encode(), iter([b" "] * (routes.MAX_BODY_BYTES + 1))):
        response = raw_save(admin, food, content)
        assert (response.status_code, response.json()) == (
            413,
            {"detail": "request_too_large"},
        )
    assert rows(database_url_in_use, "spending_total") == []


@pytest.mark.parametrize(
    ("chunks", "allowed"),
    [([b"a" * 4000, b"b" * 96], True), ([b"a" * 4096, b"b"], False)],
)
def test_request_size_is_checked_before_each_chunk_is_kept(chunks, allowed):
    async def receive():
        part = chunks.pop(0)
        return {"type": "http.request", "body": part, "more_body": bool(chunks)}

    request = Request({"type": "http", "method": "PUT", "headers": []}, receive)
    if allowed:
        assert len(asyncio.run(routes.raw_body(request))) == 4096
    else:
        with pytest.raises(HTTPException) as refused:
            asyncio.run(routes.raw_body(request))
        assert refused.value.status_code == 413


def test_e4_households_are_separate(admin, database_url_in_use):
    alex = opened(admin)
    alex_food = category(alex, "Food")["id"]
    check_shape(save(admin, alex_food, "100.00", "Alex's"))
    neighbour = neighbour_in_another_household(admin, database_url_in_use)

    # Lee has seen nothing of Alex's household before opening.
    assert check_shape(neighbour.get(MONTH))["categories"] == []
    lee = opened(neighbour)
    assert {item["id"] for item in lee["categories"]}.isdisjoint(
        item["id"] for item in alex["categories"]
    )
    lee_food = category(lee, "Food")["id"]
    before = rows(database_url_in_use, "spending_total")
    response = save(neighbour, alex_food, "999.00", "Lee's")
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "category_not_found"},
    )
    assert rows(database_url_in_use, "spending_total") == before
    assert category(check_shape(neighbour.get(MONTH)), "Food")["total"] is None
    check_shape(save(neighbour, lee_food, "5.00"))
    assert category(check_shape(admin.get(MONTH)), "Food")["total"] == {
        "amount": "100.00",
        "description": "Alex's",
    }


def test_e4_another_member_of_the_household_sees_and_changes_the_same_totals(admin):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "100.00"))
    add_member(admin, "sam")
    member = new_client(admin.app)
    assert local_signin(member, "sam").status_code == 200
    change_password(member, "another made-up password for tests")
    assert (
        local_signin(member, "sam", "another made-up password for tests").status_code
        == 200
    )
    assert category(check_shape(member.get(MONTH)), "Food")["total"]["amount"] == (
        "100.00"
    )
    assert category(check_shape(save(member, food, "7")), "Food")["total"] == {
        "amount": "7.00",
        "description": None,
    }
    assert category(check_shape(admin.get(MONTH)), "Food")["total"]["amount"] == "7.00"


def remove(client, category_id, month=MONTH, headers=None):
    return client.delete(
        f"{month}/totals/{category_id}",
        headers=session_headers(client) if headers is None else headers,
    )


def test_e1_delete_clears_only_that_total_and_survives_a_reload(
    admin, database_url_in_use
):
    page = opened(admin)
    food, housing = category(page, "Food")["id"], category(page, "Housing")["id"]
    check_shape(save(admin, food, "1,150.00", "Dinner", f"{SPENDING}/2027-06"))
    check_shape(save(admin, food, "1,150.00", "Dinner"))
    check_shape(save(admin, housing, "900.00"))
    page = check_shape(remove(admin, food))
    assert category(page, "Food")["total"] is None
    assert category(page, "Housing")["total"]["amount"] == "900.00"
    assert check_shape(admin.get(MONTH)) == page
    # The earlier month keeps its own total.
    june = check_shape(admin.get(f"{SPENDING}/2027-06"))
    assert category(june, "Food")["total"]["amount"] == "1150.00"
    assert len(rows(database_url_in_use, "spending_total")) == 2


def test_e1_a_zero_total_can_be_deleted(admin, database_url_in_use):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "0"))
    assert category(check_shape(remove(admin, food)), "Food")["total"] is None
    assert rows(database_url_in_use, "spending_total") == []


def test_e3_deleting_a_total_that_is_already_gone_is_not_an_error(admin):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food))
    first = check_shape(remove(admin, food))
    assert check_shape(remove(admin, food)) == first
    # A category that never had a total behaves the same.
    housing = category(first, "Housing")["id"]
    assert check_shape(remove(admin, housing)) == first


def test_e3_two_deletes_at_once_both_succeed(admin, database_url_in_use):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food))
    headers = session_headers(admin)

    def delete(_):
        return remove(admin, food, headers=headers).status_code

    with ThreadPoolExecutor(4) as pool:
        assert set(pool.map(delete, range(8))) == {200}
    assert rows(database_url_in_use, "spending_total") == []


def test_n1_delete_checks_month_and_id(admin, database_url_in_use):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food))
    before = rows(database_url_in_use, "spending_total")
    assert remove(admin, "not-an-id").status_code == 422
    assert remove(admin, "{" + str(uuid4()) + "}").status_code == 422
    for month in ("2027-08", "1999-12", "2027-7", "2027-07%20", "2027-13"):
        assert remove(admin, food, f"{SPENDING}/{month}").status_code == 404
    response = remove(admin, uuid4())
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "category_not_found"},
    )
    assert rows(database_url_in_use, "spending_total") == before


def test_n1_lee_cannot_delete_alexs_total_and_lees_totals_are_unaffected(
    admin, database_url_in_use
):
    alex_food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, alex_food, "100.00", "Alex's"))
    neighbour = neighbour_in_another_household(admin, database_url_in_use)
    lee_food = category(opened(neighbour), "Food")["id"]
    check_shape(save(neighbour, lee_food, "5.00"))
    before = rows(database_url_in_use, "spending_total")
    response = remove(neighbour, alex_food)
    assert (response.status_code, response.json()) == (
        404,
        {"detail": "category_not_found"},
    )
    assert rows(database_url_in_use, "spending_total") == before
    # Alex deleting Alex's own total leaves Lee's alone.
    check_shape(remove(admin, alex_food))
    assert category(check_shape(neighbour.get(MONTH)), "Food")["total"] == {
        "amount": "5.00",
        "description": None,
    }


def test_n1_another_member_can_delete_the_households_total(admin):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food))
    add_member(admin, "sam")
    member = new_client(admin.app)
    assert local_signin(member, "sam").status_code == 200
    change_password(member, "another made-up password for tests")
    assert (
        local_signin(member, "sam", "another made-up password for tests").status_code
        == 200
    )
    assert category(check_shape(remove(member, food)), "Food")["total"] is None
    assert category(check_shape(admin.get(MONTH)), "Food")["total"] is None


def test_e4_a_delete_that_fails_in_the_database_changes_nothing(
    admin, database_url_in_use, caplog
):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "10.00", "Kept"))
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    query(database_url_in_use, "ALTER TABLE spending_total RENAME COLUMN month TO x")
    response = remove(client, food)
    query(database_url_in_use, "ALTER TABLE spending_total RENAME COLUMN x TO month")
    assert response.status_code == 500
    assert "Kept" not in response.text + caplog.text
    assert category(check_shape(admin.get(MONTH)), "Food")["total"] == {
        "amount": "10.00",
        "description": "Kept",
    }


def every_route(client, headers):
    return [
        client.post(f"{SPENDING}/open", headers=headers),
        client.get(MONTH),
        client.delete(f"{MONTH}/totals/{uuid4()}", headers=headers),
        client.put(
            f"{MONTH}/totals/{uuid4()}",
            headers=headers,
            json={"amount": "1", "description": None},
        ),
    ]


@pytest.mark.parametrize("state", ["signed out", "expired", "disabled", "off"])
def test_e4_all_routes_require_current_sign_in(
    admin, database_url_in_use, monkeypatch, state
):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "100.00"))
    headers = session_headers(admin)
    before = [
        rows(database_url_in_use, table)
        for table in ("spending_setup", "spending_category", "spending_total")
    ]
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
    responses = every_route(client, headers)
    assert {r.status_code for r in responses} == {503 if state == "off" else 401}
    assert all("Food" not in r.text and "100.00" not in r.text for r in responses)
    assert before == [
        rows(database_url_in_use, table)
        for table in ("spending_setup", "spending_category", "spending_total")
    ]


def test_e4_writes_need_csrf_and_origin(admin, database_url_in_use):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "100.00"))
    headers = session_headers(admin)
    before = rows(database_url_in_use, "spending_total")
    for rejected in (
        {"Origin": ORIGIN},
        {},
        {**headers, "X-CSRF-Token": "wrong"},
        {**headers, "Origin": "https://another.example.test"},
        {"X-CSRF-Token": headers["X-CSRF-Token"]},
    ):
        responses = [
            admin.post(f"{SPENDING}/open", headers=rejected),
            admin.put(
                f"{MONTH}/totals/{food}",
                headers=rejected,
                json={"amount": "9", "description": None},
            ),
            admin.delete(f"{MONTH}/totals/{food}", headers=rejected),
        ]
        assert {r.status_code for r in responses} == {403}
    assert rows(database_url_in_use, "spending_total") == before


def test_e5_failed_saves_and_loads_say_nothing_private(
    admin, database_url_in_use, caplog, capfd
):
    page = opened(admin)
    food = category(page, "Food")["id"]
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    before = rows(database_url_in_use, "spending_total")

    query(
        database_url_in_use,
        "ALTER TABLE spending_total RENAME TO unavailable_spending",
    )
    amount, description = "76543.21", "Sam Sample's dentist"
    responses = [
        save(client, food, amount, description),
        client.get(MONTH),
        client.post(f"{SPENDING}/open", headers=session_headers(client)),
    ]
    assert {response.status_code for response in responses} == {500}
    with pytest.raises(DatabaseError, match="UndefinedTable") as failed:
        routes.whole_month(
            next(iter(query(database_url_in_use, "SELECT id FROM household")))["id"],
            date(2027, 7, 1),
            date(2027, 7, 1),
        )
    captured = capfd.readouterr()
    output = "".join(response.text for response in responses)
    output += (
        caplog.text
        + captured.out
        + captured.err
        + "".join(traceback.format_exception(failed.value))
    )
    for private in (amount, "Sam Sample", "dentist", "Food"):
        assert private not in output
    query(
        database_url_in_use,
        "ALTER TABLE unavailable_spending RENAME TO spending_total",
    )
    assert rows(database_url_in_use, "spending_total") == before


def test_e5_a_save_that_fails_in_the_database_changes_nothing(
    admin, database_url_in_use, caplog
):
    food = category(opened(admin), "Food")["id"]
    check_shape(save(admin, food, "10.00", "Kept"))
    client = TestClient(admin.app, base_url=ORIGIN, raise_server_exceptions=False)
    signin(client)
    query(database_url_in_use, "ALTER TABLE spending_total RENAME COLUMN amount TO x")
    assert save(client, food, "55.55", "Lost").status_code == 500
    query(database_url_in_use, "ALTER TABLE spending_total RENAME COLUMN x TO amount")
    assert "55.55" not in caplog.text and "Lost" not in caplog.text
    assert category(check_shape(admin.get(MONTH)), "Food")["total"] == {
        "amount": "10.00",
        "description": "Kept",
    }


def test_n7_spending_migration_keeps_profiles_accounts_and_sessions(
    admin, database_url_in_use
):
    config = Config(ROOT / "src/api/alembic.ini")
    command.downgrade(config, "008_adult_pay")
    assert (
        admin.put(
            f"{PREFIX}/api/household-profile",
            json={"name": "Alex Example", "birth_date": "1985-06-15"},
            headers=session_headers(admin),
        ).status_code
        == 200
    )
    profile = admin.get(f"{PREFIX}/api/household-profile").json()
    session = admin.cookies["wellspent_session"]
    users = query(database_url_in_use, "SELECT * FROM app_user")
    command.upgrade(config, "head")
    assert admin.cookies["wellspent_session"] == session
    assert admin.get(f"{PREFIX}/api/household-profile").json() == profile
    assert query(database_url_in_use, "SELECT * FROM app_user") == users
    assert len(opened(admin)["categories"]) == 9


# Pay in the month (story 4)
PROFILE = f"{PREFIX}/api/household-profile"
PAY = f"{PREFIX}/api/pay"
TWICE = {
    "no_salary": False,
    "salary": "$51,600",
    "schedule": "twice_a_month",
    "payday": None,
    "days": [6, 20],
}
MONTHLY = {**TWICE, "salary": "$38,400", "schedule": "monthly", "days": [15]}
NO_SALARY: dict[str, Any] = {
    "no_salary": True,
    "salary": None,
    "schedule": None,
    "payday": None,
    "days": [],
}


def at(day, utc_hour=18):
    return datetime(*day, utc_hour, tzinfo=UTC)


def put_pay(client, year, who, body):
    response = client.put(
        f"{PAY}/{year}/{who}", json=body, headers=session_headers(client)
    )
    assert response.status_code == 200, response.text


def alex_and_sam(client, year=2026):
    adult = added_adult(client)
    put_pay(client, year, "owner", TWICE)
    put_pay(client, year, f"other-adult/{adult}", MONTHLY)
    return adult


def month_page(client, month):
    return check_shape(client.get(f"{SPENDING}/{month}"))


def test_e1_each_pay_in_the_month_is_listed_and_arrived_pay_is_counted(admin, clock):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    page = month_page(admin, "2026-11")
    assert page["month_over"] is True and page["pay_error"] is False
    assert [(a["role"], a["state"]) for a in page["adults"]] == [
        ("owner", "estimated"),
        ("other_adult", "estimated"),
    ]
    assert page["adults"][0]["pays"] == [
        {"payday": "2026-11-06", "arrived": True, "amount": "2150.00"},
        {"payday": "2026-11-20", "arrived": True, "amount": "2150.00"},
    ]
    assert page["adults"][1]["pays"] == [
        {"payday": "2026-11-15", "arrived": True, "amount": "3200.00"}
    ]
    assert page["arrived_total"] == "7500.00"


def test_e1_the_months_pay_matches_the_pay_page(admin, clock):
    clock(at((2026, 12, 15)))
    alex_and_sam(admin)
    year = admin.get(f"{PAY}/2026").json()
    for number in range(1, 13):
        page = month_page(admin, f"2026-{number:02d}")
        for shown, adult in zip(page["adults"], year["adults"], strict=True):
            expected = [
                {"payday": p["payday"], "arrived": p["arrived"], "amount": p["full"]}
                for p in adult["estimate"]["pays"]
                if p["payday"].startswith(f"2026-{number:02d}")
            ]
            assert shown["pays"] == expected


def test_e2_a_pay_that_has_not_arrived_is_listed_and_not_counted(admin, clock):
    clock(at((2026, 12, 29)))
    adult = added_adult(admin)
    put_pay(admin, 2026, "owner", TWICE)
    put_pay(admin, 2026, f"other-adult/{adult}", {**MONTHLY, "days": [31]})
    page = month_page(admin, "2026-12")
    assert page["month_over"] is False
    assert page["adults"][1]["pays"] == [
        {"payday": "2026-12-31", "arrived": False, "amount": "3200.00"}
    ]
    assert [p["arrived"] for p in page["adults"][0]["pays"]] == [True, True]
    assert page["arrived_total"] == "4300.00"
    # The last day of the month is not yet the end of it.
    clock(at((2026, 12, 31)))
    page = month_page(admin, "2026-12")
    assert page["month_over"] is False and page["arrived_total"] == "7500.00"
    clock(at((2027, 1, 1)))
    assert month_page(admin, "2026-12")["month_over"] is True


def test_e3_adults_without_pay_say_why_and_count_nothing(admin, clock):
    clock(at((2026, 12, 1)))
    adult = added_adult(admin)
    page = month_page(admin, "2026-11")
    assert [a["state"] for a in page["adults"]] == ["not_entered", "not_entered"]
    assert page["arrived_total"] == "0.00"
    put_pay(admin, 2026, f"other-adult/{adult}", NO_SALARY)
    put_pay(admin, 2026, "owner", TWICE)
    profile = admin.put(
        PROFILE,
        json={"name": "Alex Example", "birth_date": "1950-01-01"},
        headers=session_headers(admin),
    )
    assert profile.status_code == 200
    page = month_page(admin, "2026-11")
    assert [(a["state"], a["pays"]) for a in page["adults"]] == [
        ("out_of_range", []),
        ("no_salary", []),
    ]
    assert page["arrived_total"] == "0.00"


def test_e3_a_year_with_no_pay_saved_reads_as_not_entered(admin, clock):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    page = month_page(admin, "2025-06")
    assert [a["state"] for a in page["adults"]] == ["not_entered", "not_entered"]
    assert page["arrived_total"] == "0.00"


def test_e3_the_no_rules_state_reads_as_not_entered(monkeypatch):
    adult = SimpleNamespace(
        role="owner",
        name=None,
        result=SimpleNamespace(state="no_rules", estimate=None),
    )
    monkeypatch.setattr(
        pay_month,
        "read_year",
        lambda *_, **__: SimpleNamespace(adults=[adult], rules=True),
    )
    page = pay_month.pay_for_month(uuid4(), date(2026, 11, 1), date(2026, 12, 1))
    assert page["pay_error"] is False and page["arrived_total"] == "0.00"
    assert page["adults"] == [
        {"role": "owner", "name": None, "state": "not_entered", "pays": []}
    ]


def alberta(*when):
    """An Alberta wall-clock time as the instant the API's clock would read."""
    return datetime(*when, tzinfo=routes.details.ALBERTA).astimezone(UTC)


def test_e1_one_clock_reading_is_used_at_midnight_at_the_end_of_the_month(
    admin, clock, monkeypatch
):
    before, after = alberta(2026, 11, 30, 23, 59), alberta(2026, 12, 1, 0, 1)
    clock(before)
    readings = iter([before])
    # The first reading is still November 30; every later one is December 1.
    monkeypatch.setattr(routes.details, "now", lambda: next(readings, after))
    page = opened(admin)
    assert page["month"] == "2026-11" and page["month_over"] is False


def test_e1_late_evening_on_the_last_day_is_still_the_month_and_not_over(admin, clock):
    clock(alberta(2026, 11, 30, 23, 30))
    alex_and_sam(admin)
    page = opened(admin)
    assert page["month"] == "2026-11" and page["month_over"] is False
    assert admin.get(f"{SPENDING}/2026-12").status_code == 404
    clock(alberta(2026, 12, 1, 0, 30))
    assert opened(admin)["month"] == "2026-12"
    assert month_page(admin, "2026-11")["month_over"] is True


def test_e5_a_pay_that_cannot_be_read_is_an_error_not_an_empty_list(
    admin, clock, monkeypatch, caplog
):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)

    def broken(*_, **__):
        raise RuntimeError("Alex Example 2150.00")

    monkeypatch.setattr(pay_month, "read_year", broken)
    page = month_page(admin, "2026-11")
    assert page["pay_error"] is True and page["adults"] is None
    assert "Alex Example" not in caplog.text and "2150" not in caplog.text


def test_n1_pay_stays_in_its_household_and_needs_sign_in(
    admin, clock, database_url_in_use
):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    lee = neighbour_in_another_household(admin, database_url_in_use)
    put_pay(lee, 2026, "owner", MONTHLY)
    alex = month_page(admin, "2026-11")
    assert alex["arrived_total"] == "7500.00" and len(alex["adults"]) == 2
    other = month_page(lee, "2026-11")
    assert other["arrived_total"] == "3200.00" and len(other["adults"]) == 1
    signed_out = new_client(admin.app)
    response = signed_out.get(f"{SPENDING}/2026-11")
    assert response.status_code == 401
    assert "2150" not in response.text and "Alex" not in response.text


def test_e3_a_save_still_returns_the_new_total_when_pay_cannot_be_read(
    admin, clock, monkeypatch, database_url_in_use
):
    clock(at((2026, 12, 1)))
    food = category(opened(admin), "Food")["id"]

    def broken(*_, **__):
        raise RuntimeError("Alex Example 2150.00")

    monkeypatch.setattr(pay_month, "read_year", broken)
    page = check_shape(save(admin, food, "321.00", month=f"{SPENDING}/2026-12"))
    assert page["pay_error"] is True and page["adults"] is None
    assert category(page, "Food")["total"] == {"amount": "321.00", "description": None}
    assert [row["amount"] for row in rows(database_url_in_use, "spending_total")] == [
        321
    ]
    page = check_shape(remove(admin, food, month=f"{SPENDING}/2026-12"))
    assert page["pay_error"] is True
    assert category(page, "Food")["total"] is None


@pytest.mark.parametrize("state", ["disabled", "off"])
def test_n1_pay_needs_a_current_account_and_sign_in(
    admin, clock, database_url_in_use, monkeypatch, state
):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    client = admin
    if state == "disabled":
        query(database_url_in_use, "UPDATE app_user SET active = false")
    else:
        monkeypatch.setenv("AUTH_MODE", "disabled")
        client = new_client(create_app(f"{ORIGIN}{PREFIX}"))
    response = client.get(f"{SPENDING}/2026-11")
    assert response.status_code == (503 if state == "off" else 401)
    assert "2150" not in response.text and "Alex" not in response.text
    assert "arrived_total" not in response.text


# What's left (story 5)
LEFT_MONTH = f"{SPENDING}/2026-11"


def fill(client, amounts, skip=()):
    """Type a total in every category (except those skipped), the first ones from amounts."""
    page = month_page(client, "2026-11")
    names = [item["name"] for item in page["categories"]]
    for name, amount in zip(names, amounts + ["0.00"] * len(names), strict=False):
        if name not in skip:
            saved = save(client, category(page, name)["id"], amount, month=LEFT_MONTH)
            assert saved.status_code == 200, saved.text
    return month_page(client, "2026-11")


def test_e1_left_is_arrived_pay_minus_every_total(admin, clock):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    opened(admin)
    page = fill(admin, ["4,000.00", "190.00"])
    assert page["left"] == {"amount": "3310.00", "over": False}


def test_e2_overspending_is_an_amount_with_over_set_and_exactly_zero_is_not_over(
    admin, clock
):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    opened(admin)
    assert fill(admin, ["7,850.00"])["left"] == {"amount": "350.00", "over": True}
    assert fill(admin, ["7,500.00"])["left"] == {"amount": "0.00", "over": False}


def test_e3_everyone_with_no_salary_is_zero_pay_not_a_gap(admin, clock):
    clock(at((2026, 12, 1)))
    adult = added_adult(admin)
    put_pay(admin, 2026, "owner", NO_SALARY)
    put_pay(admin, 2026, f"other-adult/{adult}", NO_SALARY)
    opened(admin)
    page = fill(admin, ["400.00"])
    assert page["arrived_total"] == "0.00"
    assert page["left"] == {"amount": "400.00", "over": True}


def test_e5_no_amount_while_the_month_is_not_over(admin, clock):
    clock(at((2026, 12, 29)))
    alex_and_sam(admin)
    opened(admin)
    page = fill(admin, ["1.00"])
    page = check_shape(admin.get(f"{SPENDING}/2026-12"))
    assert page["month_over"] is False and page["left"] is None


def test_e5_no_amount_when_an_adults_pay_is_missing(admin, clock):
    clock(at((2026, 12, 1)))
    adult = added_adult(admin)
    put_pay(admin, 2026, "owner", TWICE)
    opened(admin)
    page = fill(admin, ["1.00"])
    assert page["adults"][1]["state"] == "not_entered" and page["left"] is None
    put_pay(admin, 2026, f"other-adult/{adult}", NO_SALARY)
    assert month_page(admin, "2026-11")["left"] is not None


def test_e5_no_amount_when_a_category_has_nothing_entered(admin, clock):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    opened(admin)
    page = fill(admin, ["1.00"], skip=("Other",))
    assert category(page, "Other")["total"] is None and page["left"] is None


def test_e5_no_amount_when_pay_cannot_be_read(admin, clock, monkeypatch):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    opened(admin)
    fill(admin, ["1.00"])

    def broken(*_, **__):
        raise RuntimeError("boom")

    monkeypatch.setattr(pay_month, "read_year", broken)
    page = month_page(admin, "2026-11")
    assert page["pay_error"] is True and page["left"] is None


def _adults(*states):
    return [{"role": "owner", "name": None, "state": s, "pays": []} for s in states]


@pytest.mark.parametrize("unknown", ["not_entered", "out_of_range", "no_rules"])
def test_e5_every_unknown_pay_state_is_a_gap(unknown, monkeypatch):
    from decimal import Decimal

    from app.features.spending.left import left_for

    adult = SimpleNamespace(
        role="owner",
        name=None,
        result=SimpleNamespace(state=unknown, estimate=None),
    )
    monkeypatch.setattr(
        pay_month,
        "read_year",
        lambda *_, **__: SimpleNamespace(adults=[adult], rules=True),
    )
    pay = pay_month.pay_for_month(uuid4(), date(2026, 11, 1), date(2026, 12, 1))
    assert left_for(True, pay, [Decimal("1.00")]) is None


def test_e5_a_no_salary_adult_next_to_a_not_entered_adult_is_still_a_gap():
    from decimal import Decimal

    from app.features.spending.left import left_for

    pay = {
        "pay_error": False,
        "adults": _adults("no_salary", "not_entered"),
        "arrived_total": "0.00",
    }
    assert left_for(True, pay, [Decimal("1.00")]) is None


def test_n1_left_is_exact_decimal_cents():
    from decimal import Decimal

    from app.features.spending.left import left_for, work_out

    totals = [Decimal("0.10"), Decimal("0.20"), Decimal("0.01")]
    assert work_out(Decimal("0.31"), totals) == {"amount": "0.00", "over": False}
    pay = {"pay_error": False, "adults": [], "arrived_total": "0.31"}
    assert left_for(True, pay, totals) == {"amount": "0.00", "over": False}
    assert left_for(True, pay, []) is None


# Why what's left isn't shown (story 6)
def reasons(page):
    return [(item["reason"], item["role"]) for item in page["not_shown"]]


def test_e1_no_spending_entered_is_the_reason(admin, clock):
    clock(at((2026, 12, 1)))
    alex_and_sam(admin)
    opened(admin)
    page = month_page(admin, "2026-11")
    assert page["left"] is None
    assert reasons(page) == [("no_spending", None)]
    # Typing one total takes the reason away.
    page = fill(admin, ["1.00"])
    assert page["not_shown"] == [] and page["left"] is not None


def test_e2_a_year_with_no_pay_rules_says_so_and_a_total_can_still_be_saved(
    admin, clock
):
    clock(at((2026, 12, 1)))
    opened(admin)
    page = month_page(admin, "2025-06")
    assert reasons(page) == [("no_rules", None), ("no_spending", None)]
    food = category(page, "Food")["id"]
    saved = save(admin, food, "12.00", month=f"{SPENDING}/2025-06")
    assert saved.status_code == 200, saved.text
    page = saved.json()
    assert page["left"] is None and reasons(page) == [("no_rules", None)]


def test_e3_pay_not_entered_names_the_adult_when_nobody_else_has_a_salary(admin, clock):
    clock(at((2026, 12, 1)))
    opened(admin)
    page = fill(admin, ["1.00"])
    assert page["left"] is None
    assert reasons(page) == [("not_entered", "owner")]


def test_e3_pay_that_cannot_be_estimated_because_of_age_is_a_reason(
    admin, clock, monkeypatch
):
    clock(at((2026, 12, 1)))
    adult = SimpleNamespace(
        role="owner",
        name="Alex",
        result=SimpleNamespace(state="out_of_range", estimate=None),
    )
    monkeypatch.setattr(
        pay_month,
        "read_year",
        lambda *_, **__: SimpleNamespace(adults=[adult], rules=True),
    )
    page = month_page(admin, "2026-11")
    assert reasons(page) == [("out_of_range", "owner"), ("no_spending", None)]


def test_e3_an_adult_with_an_estimate_means_a_gap_is_not_a_reason_here(admin, clock):
    clock(at((2026, 12, 1)))
    added_adult(admin)
    put_pay(admin, 2026, "owner", TWICE)
    opened(admin)
    page = fill(admin, ["1.00"])
    assert [a["state"] for a in page["adults"]] == ["estimated", "not_entered"]
    assert page["left"] is None
    assert page["not_shown"] == []


def test_e3_a_gap_with_a_no_salary_adult_beside_it_still_names_the_gap(admin, clock):
    clock(at((2026, 12, 1)))
    adult = added_adult(admin)
    put_pay(admin, 2026, f"other-adult/{adult}", NO_SALARY)
    opened(admin)
    page = fill(admin, ["1.00"])
    assert [a["state"] for a in page["adults"]] == ["not_entered", "no_salary"]
    assert page["left"] is None
    assert reasons(page) == [("not_entered", "owner")]


def test_e3_a_no_salary_adult_beside_an_estimate_gives_no_reason(admin, clock):
    clock(at((2026, 12, 1)))
    adult = added_adult(admin)
    put_pay(admin, 2026, "owner", TWICE)
    put_pay(admin, 2026, f"other-adult/{adult}", NO_SALARY)
    opened(admin)
    page = fill(admin, ["1.00"])
    assert page["left"] is not None
    assert page["not_shown"] == []


def test_e2_a_year_with_no_rules_and_two_adults_gives_one_no_rules_line(admin, clock):
    clock(at((2026, 12, 1)))
    added_adult(admin)
    opened(admin)
    page = month_page(admin, "2025-06")
    assert reasons(page) == [("no_rules", None), ("no_spending", None)]


def test_e1_a_total_of_exactly_zero_counts_as_entered(admin, clock):
    clock(at((2026, 12, 1)))
    opened(admin)
    page = fill(admin, [])
    assert all(c["total"] is not None for c in page["categories"])
    assert reasons(page) == [("not_entered", "owner")]


def test_not_shown_for_with_no_totals_lists_no_spending():
    from decimal import Decimal

    from app.features.spending.left import not_shown_for

    pay = {"pay_error": False, "adults": [], "arrived_total": "0.00"}
    assert not_shown_for(pay, []) == [{"reason": "no_spending", "role": None}]
    assert not_shown_for(pay, [Decimal("0.00")]) == []
    assert not_shown_for(pay, [None, Decimal("0.00")]) == []


def test_e4_two_reasons_are_both_listed(admin, clock):
    clock(at((2026, 12, 1)))
    added_adult(admin)
    opened(admin)
    page = month_page(admin, "2026-11")
    assert reasons(page) == [
        ("not_entered", "owner"),
        ("not_entered", "other_adult"),
        ("no_spending", None),
    ]


def test_reasons_never_hold_a_name_or_an_amount(admin, clock):
    clock(at((2026, 12, 1)))
    added_adult(admin)
    opened(admin)
    save(
        admin,
        category(month_page(admin, "2026-11"), "Food")["id"],
        "1.00",
        month=LEFT_MONTH,
    )
    page = month_page(admin, "2026-11")
    assert page["not_shown"], page
    text = str(page["not_shown"])
    assert "1.00" not in text and "Alex" not in text


def test_no_reasons_when_pay_cannot_be_read(admin, clock, monkeypatch):
    clock(at((2026, 12, 1)))

    def broken(*_, **__):
        raise RuntimeError("boom")

    monkeypatch.setattr(pay_month, "read_year", broken)
    page = month_page(admin, "2026-11")
    assert page["pay_error"] is True and page["not_shown"] == []
