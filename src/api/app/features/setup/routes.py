"""Save and read a household's setup.

Setup belongs to the household, not to the account that filled it in, so every
query is limited to the household of the signed-in session.
"""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Body, HTTPException, Request

from app.features.setup.about_you import age_on, clean_name, parse_birth_date, today
from app.modules.database import run_query

router = APIRouter(prefix="/api/setup")


def household_id(request: Request) -> UUID:
    household: UUID = request.state.session["household_id"]
    return household


def saved_setup(household: UUID) -> dict[str, Any]:
    rows = run_query(
        "SELECT step, name, birth_date FROM household_setup WHERE household_id = %s",
        (household,),
    )
    if not rows:
        return {"step": "about_you", "name": None, "birth_date": None, "age": None}
    birth_date = rows[0]["birth_date"]
    return {**rows[0], "age": age_on(today(), birth_date) if birth_date else None}


@router.get("")
def read_setup(request: Request) -> dict[str, Any]:
    return saved_setup(household_id(request))


@router.put("/about-you")
def save_about_you(
    request: Request, body: Annotated[Any, Body()] = None
) -> dict[str, Any]:
    # The body is checked here because FastAPI's own error for a bad one is a list,
    # and the web app can only show a message.
    entered = body if isinstance(body, dict) else {}
    try:
        name = clean_name(entered.get("name"))
        birth_date = parse_birth_date(entered.get("birth_date"))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    household = household_id(request)
    run_query(
        """INSERT INTO household_setup (household_id, step, name, birth_date)
           VALUES (%s, 'summary', %s, %s)
           ON CONFLICT (household_id) DO UPDATE
           SET name = excluded.name, birth_date = excluded.birth_date""",
        (household, name, birth_date),
    )
    return saved_setup(household)


@router.post("/about-you/skip")
def skip_about_you(request: Request) -> dict[str, Any]:
    """Move on without answers, keeping any that someone else already saved."""
    household = household_id(request)
    run_query(
        """INSERT INTO household_setup (household_id, step) VALUES (%s, 'summary')
           ON CONFLICT (household_id) DO NOTHING""",
        (household,),
    )
    return saved_setup(household)


@router.post("/finish")
def finish_setup(request: Request) -> dict[str, Any]:
    household = household_id(request)
    run_query(
        "UPDATE household_setup SET step = 'done' WHERE household_id = %s",
        (household,),
    )
    return saved_setup(household)
