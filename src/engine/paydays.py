"""Calendar paydays and their rounded gross pay."""

from calendar import monthrange
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from engine import as_money

Schedule = Literal["weekly", "two_weeks", "twice_a_month", "monthly"]


def paydays(
    year: int, schedule: Schedule, payday: date | None, days: tuple[int, ...]
) -> tuple[date, ...]:
    if schedule in ("weekly", "two_weeks"):
        if payday is None or payday.year != year or days:
            raise ValueError("Expected one payday in the pay year")
        step = 7 if schedule == "weekly" else 14
        first = date(year, 1, 1).toordinal()
        end = date(year, 12, 31).toordinal()
        return tuple(
            date.fromordinal(day)
            for day in range(first + (payday.toordinal() - first) % step, end + 1, step)
        )

    match schedule:
        case "monthly":
            count = 1
        case "twice_a_month":
            count = 2
        case _:
            raise ValueError("Unknown payday schedule")
    if (
        payday is not None
        or len(days) != count
        or any(not 1 <= day <= 31 for day in days)
    ):
        raise ValueError("Invalid days of the month")

    dates: list[date] = []
    for month in range(1, 13):
        last = monthrange(year, month)[1]
        month_days = sorted(min(day, last) for day in days)
        if len(set(month_days)) != count:
            raise ValueError("Paydays in a month must be distinct")
        dates.extend(date(year, month, day) for day in month_days)
    return tuple(dates)


def full_pay(salary: Decimal, count: int) -> Decimal:
    if count <= 0:
        raise ValueError("Payday count must be positive")
    return (as_money(salary) / count).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
