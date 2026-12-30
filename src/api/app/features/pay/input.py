"""Read a pay request without echoing rejected values."""

import json
import re
from decimal import Decimal
from typing import Any

from fastapi import HTTPException

from app.features.household_profile.details import parse_date
from engine.pay import SavedPay
from engine.paydays import Schedule

FIELDS = {"no_salary", "salary", "schedule", "payday", "days"}
SALARY = re.compile(
    r"\$?(?:(?:[0-9]{1,7}|[0-9]{1,3}(?:,[0-9]{3}){1,2})(?:\.[0-9]{0,2})?|\.[0-9]{1,2})"
)
SCHEDULES: dict[str, Schedule] = {
    "weekly": "weekly",
    "two_weeks": "two_weeks",
    "twice_a_month": "twice_a_month",
    "monthly": "monthly",
}


def refuse(code: str) -> HTTPException:
    return HTTPException(status_code=422, detail=code)


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Repeated field")
        fields[key] = value
    return fields


def read_salary(value: str | None) -> Decimal:
    if value is None:
        raise refuse("salary_missing")
    if len(value) > 20:
        raise refuse("salary_invalid")
    value = value.strip()
    if not value:
        raise refuse("salary_missing")
    if not SALARY.fullmatch(value):
        raise refuse("salary_invalid")
    salary = Decimal(value.removeprefix("$").replace(",", ""))
    if not salary:
        raise refuse("salary_zero")
    if salary > Decimal("9999999.99"):
        raise refuse("salary_invalid")
    return salary


def read_pay(body: bytes, year: int) -> SavedPay:
    # Non-integer JSON numbers can never be valid; don't turn one into a float.
    try:
        fields = json.loads(
            body,
            object_pairs_hook=unique_fields,
            parse_float=lambda _: object(),
            parse_constant=lambda _: object(),
        )
    except (ValueError, RecursionError):
        raise refuse("invalid_request") from None
    if type(fields) is not dict or fields.keys() != FIELDS:
        raise refuse("invalid_request")
    no_salary, salary, schedule, payday, days = (
        fields[key] for key in ("no_salary", "salary", "schedule", "payday", "days")
    )
    if (
        type(no_salary) is not bool
        or any(
            value is not None and type(value) is not str
            for value in (salary, schedule, payday)
        )
        or type(days) is not list
        or any(type(day) is not int for day in days)
    ):
        raise refuse("invalid_request")
    if no_salary:
        if any(value is not None for value in (salary, schedule, payday)) or days:
            raise refuse("invalid_request")
        return SavedPay(None, None)

    amount = read_salary(salary)
    if not schedule:
        raise refuse("schedule_missing")
    if schedule not in SCHEDULES:
        raise refuse("schedule_invalid")
    cadence = SCHEDULES[schedule]
    if cadence in ("weekly", "two_weeks"):
        if days:
            raise refuse("invalid_request")
        if not payday:
            raise refuse("payday_missing")
        day = parse_date(payday)
        if day is None:
            raise refuse("payday_invalid")
        if day.year != year:
            raise refuse("payday_outside_year")
        return SavedPay(amount, cadence, day)

    count = 1 if cadence == "monthly" else 2
    if payday is not None or len(days) > count:
        raise refuse("invalid_request")
    if len(days) < count:
        raise refuse("day_missing")
    if any(not 1 <= day <= 31 for day in days):
        raise refuse("day_invalid")
    if count == 2 and min(days[0], 28) == min(days[1], 28):
        raise refuse("days_clash")
    return SavedPay(amount, cadence, days=tuple(days))
