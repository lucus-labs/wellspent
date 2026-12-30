"""Read the adults and saved pay from one database snapshot."""

from dataclasses import dataclass
from datetime import date
from typing import Any, Literal
from uuid import UUID

from app.features.household_profile import details
from app.modules.database import run_query
from engine.pay import AdultYear, SavedPay, adult_year

RULE_YEARS = (2026, 2027)
READ = """SELECT profile.name, profile.birth_date,
        adult.id AS second_id, adult.name AS second_name, adult.birth_date AS second_birth_date,
        owner.year AS owner_year, owner.salary AS owner_salary, owner.schedule AS owner_schedule,
        owner.payday AS owner_payday, owner.first_day AS owner_first_day,
        owner.second_day AS owner_second_day,
        other.year AS other_year, other.salary AS other_salary, other.schedule AS other_schedule,
        other.payday AS other_payday, other.first_day AS other_first_day,
        other.second_day AS other_second_day
    FROM household
    LEFT JOIN household_profile AS profile ON profile.household_id = household.id
    LEFT JOIN second_adult AS adult ON adult.household_id = household.id
    LEFT JOIN adult_pay AS owner ON owner.household_id = household.id
        AND owner.year = %s AND owner.second_adult_id IS NULL
    LEFT JOIN adult_pay AS other ON other.household_id = household.id
        AND other.year = %s AND other.second_adult_id = adult.id
    WHERE household.id = %s"""


@dataclass(frozen=True, slots=True)
class Adult:
    role: Literal["owner", "other_adult"]
    id: UUID | None
    name: str | None
    pay: SavedPay | None
    result: AdultYear


@dataclass(frozen=True, slots=True)
class Year:
    year: int
    rules: Literal[True] | None
    adults: tuple[Adult, ...]


def saved_pay(row: dict[str, Any], prefix: str) -> SavedPay | None:
    if row[f"{prefix}_year"] is None:
        return None
    return SavedPay(
        row[f"{prefix}_salary"],
        row[f"{prefix}_schedule"],
        row[f"{prefix}_payday"],
        tuple(
            row[key]
            for key in (f"{prefix}_first_day", f"{prefix}_second_day")
            if row[key] is not None
        ),
    )


def read_year(household_id: UUID, year: int, *, today: date | None = None) -> Year:
    """Return the requested year, including years without rules."""
    if today is None:
        today = details.today()
    rules: Literal[True] | None = True if year in RULE_YEARS else None
    [row] = run_query(READ, (year, year, household_id))
    owner = saved_pay(row, "owner")
    adults = [
        Adult(
            "owner",
            None,
            row["name"],
            owner,
            adult_year(year, owner, row["birth_date"], rules, today),
        )
    ]
    if row["second_id"] is not None:
        other = saved_pay(row, "other")
        adults.append(
            Adult(
                "other_adult",
                row["second_id"],
                row["second_name"],
                other,
                adult_year(year, other, row["second_birth_date"], rules, today),
            )
        )
    return Year(year, rules, tuple(adults))
