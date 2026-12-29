"""Read and save the household's profile, and open it once for each account.

The profile belongs to the household, not to the account that filled it in. The
household and the account always come from the signed-in session, never from the
request.
"""

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.features.household_profile.details import (
    check_id,
    read_details,
    read_new_adult,
    today,
)
from app.modules.database import run_query
from engine.ages import age_on

# One statement, so both adults are from the same moment. It starts from the household,
# because either adult can have no row.
READ = """SELECT household_profile.name, household_profile.birth_date,
        second_adult.id AS second_id, second_adult.name AS second_name,
        second_adult.birth_date AS second_birth_date
    FROM household
    LEFT JOIN household_profile ON household_profile.household_id = household.id
    LEFT JOIN second_adult ON second_adult.household_id = household.id
    WHERE household.id = %s"""
SAVE = """INSERT INTO household_profile (household_id, name, birth_date)
    VALUES (%s, %s, %s)
    ON CONFLICT (household_id) DO UPDATE
    SET name = excluded.name, birth_date = excluded.birth_date"""
# Sending the same add again saves it again. If someone else was added, it changes
# nothing and returns no row.
ADD_SECOND = """INSERT INTO second_adult (household_id, id, name, birth_date)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (household_id) DO UPDATE
    SET name = excluded.name, birth_date = excluded.birth_date
    WHERE second_adult.id = excluded.id
    RETURNING id"""
CHANGE_SECOND = """UPDATE second_adult SET name = %s, birth_date = %s
    WHERE household_id = %s AND id = %s
    RETURNING id"""
REMOVE_SECOND = "DELETE FROM second_adult WHERE household_id = %s AND id = %s"
CLAIM_FIRST_OPEN = """INSERT INTO profile_opened (user_id) VALUES (%s)
    ON CONFLICT DO NOTHING
    RETURNING user_id"""

router = APIRouter(prefix="/api/household-profile")


def household_id(request: Request) -> UUID:
    household: UUID = request.state.session["household_id"]
    return household


async def raw_body(request: Request) -> bytes:
    """Skip FastAPI's own check of the body, because its error repeats what was sent."""
    return await request.body()


def with_age(name: str | None, birth_date: date | None) -> dict[str, Any]:
    age = None if birth_date is None else age_on(birth_date, today())
    return {"name": name, "birth_date": birth_date, "age": age}


def whole_profile(household: UUID) -> dict[str, Any]:
    """The first adult's details, and the second adult's if there is one."""
    [saved] = run_query(READ, (household,))
    second = None
    if saved["second_id"] is not None:
        details = with_age(saved["second_name"], saved["second_birth_date"])
        second = {"id": saved["second_id"], **details}
    return {**with_age(saved["name"], saved["birth_date"]), "second_adult": second}


@router.get("")
def read_profile(request: Request) -> dict[str, Any]:
    return whole_profile(household_id(request))


@router.put("")
def save_first_adult(
    request: Request, body: Annotated[bytes, Depends(raw_body)]
) -> dict[str, Any]:
    household = household_id(request)
    run_query(SAVE, (household, *read_details(body)))
    return whole_profile(household)


@router.post("/second-adult")
def add_second_adult(
    request: Request, body: Annotated[bytes, Depends(raw_body)]
) -> dict[str, Any]:
    household = household_id(request)
    if not run_query(ADD_SECOND, (household, *read_new_adult(body))):
        raise HTTPException(status_code=409, detail="second_adult_exists")
    return whole_profile(household)


# The id is plain text here, because FastAPI's own refusal repeats what was sent.
@router.put("/second-adult/{sent_id}")
def change_second_adult(
    request: Request, sent_id: str, body: Annotated[bytes, Depends(raw_body)]
) -> dict[str, Any]:
    """Change the second adult with this id. It never adds anyone."""
    household = household_id(request)
    adult_id = check_id(sent_id)
    if not run_query(CHANGE_SECOND, (*read_details(body), household, adult_id)):
        raise HTTPException(status_code=404, detail="second_adult_not_found")
    return whole_profile(household)


@router.delete("/second-adult/{sent_id}")
def remove_second_adult(request: Request, sent_id: str) -> dict[str, Any]:
    """Remove the second adult with this id. If they've already gone, it still works."""
    household = household_id(request)
    run_query(REMOVE_SECOND, (household, check_id(sent_id)))
    return whole_profile(household)


@router.post("/first-open")
def claim_first_open(request: Request) -> dict[str, bool]:
    """Answer true to an account's first request, and false to every later one."""
    rows = run_query(CLAIM_FIRST_OPEN, (request.state.session["id"],))
    return {"open": bool(rows)}
