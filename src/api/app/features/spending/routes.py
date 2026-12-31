"""Read and save the household's spending totals from the signed-in session.

The household always comes from the signed-in session, never from the request. Every
answer is the whole month, so the page never mixes two moments.
"""

import re
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.features.household_profile import details
from app.features.spending.input import read_total
from app.features.spending.left import left_for, not_shown_for
from app.features.spending.pay_month import month_over, pay_for_month
from app.modules.database import run_query

STARTING_CATEGORIES = (
    "Housing",
    "Food",
    "Transportation",
    "Household costs",
    "Clothing",
    "Health",
    "Personal care",
    "Recreation",
    "Other",
)
# One statement. Only the first request for a household adds the categories, even if
# two arrive together.
OPEN = """WITH claimed AS (
        INSERT INTO spending_setup (household_id) VALUES (%s)
        ON CONFLICT DO NOTHING
        RETURNING household_id
    )
    INSERT INTO spending_category (household_id, id, name)
    SELECT claimed.household_id, gen_random_uuid(), starting.name
    FROM claimed, unnest(%s::text[]) AS starting (name)"""
READ = """SELECT category.id, category.name, total.amount, total.description
    FROM spending_category AS category
    LEFT JOIN spending_total AS total
        ON total.household_id = category.household_id
        AND total.category_id = category.id AND total.month = %s
    WHERE category.household_id = %s"""
SAVE = """WITH category AS (
        SELECT household_id, id FROM spending_category
        WHERE household_id = %s AND id = %s FOR KEY SHARE
    )
    INSERT INTO spending_total (household_id, category_id, month, amount, description)
    SELECT household_id, id, %s::date, %s::numeric, %s::text FROM category
    ON CONFLICT (household_id, category_id, month) DO UPDATE
    SET amount = excluded.amount, description = excluded.description
    RETURNING category_id"""

# One statement keyed by the household, category and month. It answers with the category
# whether or not a total was there, so a total deleted a moment ago is not an error, and
# an id from another household finds nothing.
DELETE = """WITH category AS (
        SELECT id FROM spending_category WHERE household_id = %s AND id = %s
    ), removed AS (
        DELETE FROM spending_total
        WHERE household_id = %s AND category_id = %s AND month = %s
        AND EXISTS (SELECT 1 FROM category)
    )
    SELECT id FROM category"""

router = APIRouter(prefix="/api/spending")

# A valid save is a few hundred bytes. Stop reading well before parsing gets costly.
MAX_BODY_BYTES = 4096


async def raw_body(request: Request) -> bytes:
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise HTTPException(status_code=413, detail="request_too_large")
        body += chunk
    return bytes(body)


def household_id(request: Request) -> UUID:
    household: UUID = request.state.session["household_id"]
    return household


def this_month(today: date) -> date:
    return today.replace(day=1)


def month_text(month: date) -> str:
    return f"{month.year:04d}-{month.month:02d}"


def check_month(sent_month: str, today: date) -> date:
    """January 2000 to this month, written as YYYY-MM, can be read or changed."""
    # [0-9] and fullmatch: no other digits, no space or line break around it.
    if (
        re.fullmatch(r"[0-9]{4}-(0[1-9]|1[0-2])", sent_month)
        and sent_month >= "2000-01"
    ):
        month = date(int(sent_month[:4]), int(sent_month[5:]), 1)
        if month <= this_month(today):
            return month
    raise HTTPException(status_code=404, detail="month_not_offered")


def order(name: str) -> tuple[int, str]:
    if name in STARTING_CATEGORIES:
        return STARTING_CATEGORIES.index(name), name
    return len(STARTING_CATEGORIES), name


def whole_month(household: UUID, month: date, today: date) -> dict[str, Any]:
    rows = run_query(READ, (month, household))
    rows.sort(key=lambda row: (*order(row["name"]), str(row["id"])))
    over = month_over(month, today)
    pay = pay_for_month(household, month, today)
    no_rules = pay.pop("no_rules")
    amounts = [row["amount"] for row in rows]
    return {
        "month": month_text(month),
        "month_over": over,
        **pay,
        "left": left_for(over, pay, amounts),
        "not_shown": not_shown_for(pay, amounts, no_rules=no_rules),
        "categories": [
            {
                "id": row["id"],
                "name": row["name"],
                "total": None
                if row["amount"] is None
                else {
                    "amount": format(row["amount"], ".2f"),
                    "description": row["description"],
                },
            }
            for row in rows
        ],
    }


@router.post("/open")
def open_spending(request: Request) -> dict[str, Any]:
    household = household_id(request)
    today = details.today()
    month = this_month(today)
    run_query(OPEN, (household, list(STARTING_CATEGORIES)))
    return whole_month(household, month, today)


@router.get("/{sent_month}")
def read_month(request: Request, sent_month: str) -> dict[str, Any]:
    today = details.today()
    return whole_month(household_id(request), check_month(sent_month, today), today)


@router.put("/{sent_month}/totals/{sent_id}")
def save_total(
    request: Request,
    sent_month: str,
    sent_id: str,
    body: Annotated[bytes, Depends(raw_body)],
) -> dict[str, Any]:
    household = household_id(request)
    today = details.today()
    month = check_month(sent_month, today)
    category = details.check_id(sent_id)
    amount, description = read_total(body)
    if not run_query(SAVE, (household, category, month, amount, description)):
        raise HTTPException(status_code=404, detail="category_not_found")
    return whole_month(household, month, today)


@router.delete("/{sent_month}/totals/{sent_id}")
def delete_total(request: Request, sent_month: str, sent_id: str) -> dict[str, Any]:
    household = household_id(request)
    today = details.today()
    month = check_month(sent_month, today)
    category = details.check_id(sent_id)
    if not run_query(DELETE, (household, category, household, category, month)):
        raise HTTPException(status_code=404, detail="category_not_found")
    return whole_month(household, month, today)
