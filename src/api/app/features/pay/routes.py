"""Read and change pay for the household from the signed-in session."""

import re
from datetime import date
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request

from app.features.household_profile import details
from app.features.pay.input import read_pay
from app.features.pay.years import RULE_YEARS, Adult, read_year
from app.modules.database import run_query

router = APIRouter(prefix="/api/pay")

SAVE_OWNER = """INSERT INTO adult_pay (household_id, year, salary, schedule, payday, first_day, second_day)
    VALUES (%s, %s, %s, %s, %s, %s, %s)
    ON CONFLICT (household_id, year, second_adult_id) DO UPDATE SET
        salary = excluded.salary, schedule = excluded.schedule, payday = excluded.payday,
        first_day = excluded.first_day, second_day = excluded.second_day"""
SAVE_OTHER = """WITH adult AS (
        SELECT household_id, id FROM second_adult WHERE household_id = %s AND id = %s FOR KEY SHARE
    )
    INSERT INTO adult_pay (
        household_id, second_adult_id, year, salary, schedule, payday, first_day, second_day
    )
    SELECT household_id, id, %s, %s, %s, %s, %s, %s FROM adult
    ON CONFLICT (household_id, year, second_adult_id) DO UPDATE SET
        salary = excluded.salary, schedule = excluded.schedule, payday = excluded.payday,
        first_day = excluded.first_day, second_day = excluded.second_day
    RETURNING second_adult_id"""
DELETE = """DELETE FROM adult_pay
    WHERE household_id = %s AND year = %s AND second_adult_id IS NOT DISTINCT FROM %s"""


# A valid pay request is a few hundred bytes. Stop reading well before parsing gets costly.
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


def offered_years(today: date) -> list[int]:
    return sorted({*RULE_YEARS, today.year})


def check_year(sent_year: str, allowed: list[int] | tuple[int, ...]) -> int:
    if re.fullmatch(r"[0-9]{4}", sent_year) and (year := int(sent_year)) in allowed:
        return year
    raise HTTPException(status_code=404, detail="year_not_offered")


def adult_response(adult: Adult) -> dict[str, Any]:
    pay = adult.pay
    saved: dict[str, Any] | None
    if pay is None:
        saved = None
    elif pay.salary is None:
        saved = {"no_salary": True}
    else:
        saved = {
            "no_salary": False,
            "salary": format(pay.salary, ".2f"),
            "schedule": pay.schedule,
            "payday": pay.payday,
            "days": pay.days,
        }
    estimate = adult.result.estimate
    return {
        "role": adult.role,
        "id": adult.id,
        "name": adult.name,
        "age_note": adult.result.age_note,
        "pay": saved,
        "estimate": None
        if estimate is None
        else {
            "count": estimate.count,
            "pays": [
                {
                    "payday": pay.payday,
                    "arrived": pay.arrived,
                    "full": format(pay.full, ".2f"),
                }
                for pay in estimate.pays
            ],
            "months": [
                {"month": month.month, "full": format(month.full, ".2f")}
                for month in estimate.months
            ],
            "year_total": {"full": format(estimate.year_total.full, ".2f")},
        },
    }


def page(household: UUID, year: int, today: date) -> dict[str, Any]:
    result = read_year(household, year, today=today)
    return {
        "year": result.year,
        "years": offered_years(today),
        "has_rules": result.rules is not None,
        "adults": [adult_response(adult) for adult in result.adults],
    }


@router.get("")
def current_year(request: Request) -> dict[str, Any]:
    today = details.today()
    return page(household_id(request), today.year, today)


@router.get("/{sent_year}")
def chosen_year(request: Request, sent_year: str) -> dict[str, Any]:
    today = details.today()
    return page(
        household_id(request), check_year(sent_year, offered_years(today)), today
    )


def save(
    request: Request, sent_year: str, body: bytes, sent_id: str | None = None
) -> dict[str, Any]:
    year = check_year(sent_year, RULE_YEARS)
    household = household_id(request)
    today = details.today()
    adult = details.check_id(sent_id) if sent_id is not None else None
    pay = read_pay(body, year)
    first = pay.days[0] if pay.days else None
    second = pay.days[1] if len(pay.days) == 2 else None
    values = (year, pay.salary, pay.schedule, pay.payday, first, second)
    if adult is None:
        run_query(SAVE_OWNER, (household, *values))
    elif not run_query(SAVE_OTHER, (household, adult, *values)):
        raise HTTPException(status_code=404, detail="other_adult_removed")
    return page(household, year, today)


@router.put("/{sent_year}/owner")
def save_owner(
    request: Request, sent_year: str, body: Annotated[bytes, Depends(raw_body)]
) -> dict[str, Any]:
    return save(request, sent_year, body)


@router.put("/{sent_year}/other-adult/{sent_id}")
def save_other(
    request: Request,
    sent_year: str,
    sent_id: str,
    body: Annotated[bytes, Depends(raw_body)],
) -> dict[str, Any]:
    return save(request, sent_year, body, sent_id)


def delete(
    request: Request, sent_year: str, sent_id: str | None = None
) -> dict[str, Any]:
    year = check_year(sent_year, RULE_YEARS)
    household = household_id(request)
    today = details.today()
    run_query(
        DELETE,
        (household, year, details.check_id(sent_id) if sent_id is not None else None),
    )
    return page(household, year, today)


@router.delete("/{sent_year}/owner")
def delete_owner(request: Request, sent_year: str) -> dict[str, Any]:
    return delete(request, sent_year)


@router.delete("/{sent_year}/other-adult/{sent_id}")
def delete_other(request: Request, sent_year: str, sent_id: str) -> dict[str, Any]:
    return delete(request, sent_year, sent_id)
