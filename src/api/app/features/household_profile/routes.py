"""Read and save the household's profile, and open it once for each account.

The profile belongs to the household, not to the account that filled it in. The
household and the account always come from the signed-in session, never from the
request.
"""

from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.features.household_profile.details import read_details, today
from app.modules.database import run_query
from engine.ages import age_on

READ = "SELECT name, birth_date FROM household_profile WHERE household_id = %s"
SAVE = """INSERT INTO household_profile (household_id, name, birth_date)
    VALUES (%s, %s, %s)
    ON CONFLICT (household_id) DO UPDATE
    SET name = excluded.name, birth_date = excluded.birth_date
    RETURNING name, birth_date"""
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


def with_age(name: str | None = None, birth_date: date | None = None) -> dict[str, Any]:
    age = None if birth_date is None else age_on(birth_date, today())
    return {"name": name, "birth_date": birth_date, "age": age}


@router.get("")
def read_profile(request: Request) -> dict[str, Any]:
    rows = run_query(READ, (household_id(request),))
    return with_age(**rows[0]) if rows else with_age()


@router.put("")
def save_profile(
    request: Request, body: Annotated[bytes, Depends(raw_body)]
) -> dict[str, Any]:
    name, birth_date = read_details(body)
    [saved] = run_query(SAVE, (household_id(request), name, birth_date))
    return with_age(**saved)


@router.post("/first-open")
def claim_first_open(request: Request) -> dict[str, bool]:
    """Answer true to an account's first request, and false to every later one."""
    rows = run_query(CLAIM_FIRST_OPEN, (request.state.session["id"],))
    return {"open": bool(rows)}
