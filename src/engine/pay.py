"""Calculate a year's gross pay without names, identifiers or a clock."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from engine.ages import age_on
from engine.paydays import Schedule, full_pay, paydays

AgeNote = Literal["unknown", "out_of_range"] | None
PayState = Literal["not_entered", "no_salary", "out_of_range", "no_rules", "estimated"]


@dataclass(frozen=True, slots=True)
class SavedPay:
    salary: Decimal | None
    schedule: Schedule | None
    payday: date | None = None
    days: tuple[int, ...] = ()


@dataclass(frozen=True, slots=True)
class Pay:
    payday: date
    arrived: bool
    full: Decimal


@dataclass(frozen=True, slots=True)
class Month:
    month: int
    full: Decimal


@dataclass(frozen=True, slots=True)
class Total:
    full: Decimal


@dataclass(frozen=True, slots=True)
class Estimate:
    count: int
    pays: tuple[Pay, ...]
    months: tuple[Month, ...]
    year_total: Total


@dataclass(frozen=True, slots=True)
class AdultYear:
    state: PayState
    age_note: AgeNote
    estimate: Estimate | None = None


def adult_year(
    year: int,
    saved: SavedPay | None,
    birth_date: date | None,
    rules: object | None,
    today: date,
) -> AdultYear:
    age_note: AgeNote = None
    if birth_date is None:
        age_note = "unknown"
    elif (
        age_on(birth_date, date(year, 1, 1)) < 18
        or age_on(birth_date, date(year, 12, 31)) >= 70
    ):
        age_note = "out_of_range"

    if saved is None:
        return AdultYear("not_entered", age_note)
    if saved.salary is None:
        return AdultYear("no_salary", age_note)
    if age_note == "out_of_range":
        return AdultYear("out_of_range", age_note)
    if rules is None:
        return AdultYear("no_rules", age_note)
    if saved.schedule is None:
        raise ValueError("A salary needs a payday schedule")

    dates = paydays(year, saved.schedule, saved.payday, saved.days)
    full = full_pay(saved.salary, len(dates))
    months = [Decimal("0.00")] * 12
    for payday in dates:
        months[payday.month - 1] += full
    return AdultYear(
        "estimated",
        age_note,
        Estimate(
            len(dates),
            tuple(Pay(day, day <= today, full) for day in dates),
            tuple(Month(month, amount) for month, amount in enumerate(months, 1)),
            Total(sum(months, Decimal("0.00"))),
        ),
    )
