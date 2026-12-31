"""The pay that belongs to one month, read from the Pay feature.

A pay belongs to the month of its payday. It has arrived when its payday is today or
earlier. Until take-home pay exists, every amount is the pay before anything comes off.
"""

import calendar
import logging
from datetime import date
from decimal import Decimal
from typing import Any
from uuid import UUID

from app.features.pay import read_year
from engine.pay import Pay

logger = logging.getLogger(__name__)


def pay_amount(pay: Pay) -> Decimal:
    """The amount of one pay. It's the pay before anything comes off."""
    amount: Decimal = pay.full
    return amount


def month_over(month: date, today: date) -> bool:
    return today > month.replace(day=calendar.monthrange(month.year, month.month)[1])


def pay_for_month(household: UUID, month: date, today: date) -> dict[str, Any]:
    """Each adult's pay for the month. A failed read is an error, never an empty list."""
    try:
        year = read_year(household, month.year, today=today)
    except Exception as error:  # noqa: BLE001 - any failure is a pay error
        # Only the kind of failure is logged, never anything from the household.
        logger.error("Pay could not be read (%s)", type(error).__name__)
        return {
            "adults": None,
            "pay_error": True,
            "arrived_total": None,
            "no_rules": False,
        }
    total = Decimal("0.00")
    adults = []
    for adult in year.adults:
        result = adult.result
        # A year without pay rules has no pay saved, so it reads as not entered.
        state = "not_entered" if result.state == "no_rules" else result.state
        pays = []
        if result.estimate is not None:
            for pay in result.estimate.pays:
                if (pay.payday.year, pay.payday.month) != (month.year, month.month):
                    continue
                amount = pay_amount(pay)
                if pay.arrived:
                    total += amount
                pays.append(
                    {
                        "payday": pay.payday.isoformat(),
                        "arrived": pay.arrived,
                        "amount": format(amount, ".2f"),
                    }
                )
        adults.append(
            {"role": adult.role, "name": adult.name, "state": state, "pays": pays}
        )
    return {
        "adults": adults,
        "pay_error": False,
        "arrived_total": format(total, ".2f"),
        # Only for the reasons; routes.py takes it out before the page is sent.
        "no_rules": year.rules is None,
    }
