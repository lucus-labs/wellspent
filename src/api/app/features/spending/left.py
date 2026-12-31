"""What's left of a month: the pay that arrived minus every typed total.

It is plain addition and subtraction of saved cents in Decimal. It is only worked out
when the whole month can be trusted: the month is over, no adult's pay is missing, and
every category has a total. An adult with no salary this year is not missing; they count
$0.00. Otherwise there is no amount, never a guess.
"""

from decimal import Decimal
from typing import Any

# Pay states that mean the pay isn't known. "no_salary" is known: it is $0.00.
UNKNOWN_PAY = ("not_entered", "out_of_range")


def work_out(arrived: Decimal, totals: list[Decimal]) -> dict[str, Any]:
    """Arrived pay minus every total. A negative result is an overspend, never $0."""
    left = arrived - sum(totals, Decimal("0.00"))
    return {"amount": format(abs(left), ".2f"), "over": left < 0}


def left_for(
    month_over: bool,
    pay: dict[str, Any],
    totals: list[Decimal | None],
) -> dict[str, Any] | None:
    """The answer for the page, or None when it can't be worked out yet."""
    if not month_over or pay["pay_error"] or not totals:
        return None
    if any(adult["state"] in UNKNOWN_PAY for adult in pay["adults"]):
        return None
    typed = [total for total in totals if total is not None]
    if len(typed) != len(totals):
        return None
    return work_out(Decimal(pay["arrived_total"]), typed)


def not_shown_for(
    pay: dict[str, Any],
    totals: list[Decimal | None],
    no_rules: bool = False,
) -> list[dict[str, str | None]]:
    """The reasons what's left isn't shown at all, in the order the page lists them.

    A year with no pay rules, or a pay gap when nobody has an estimate, is the first
    reason. No spending entered is another, and both can apply. Other cases are not here
    yet: they say only that it can't be worked out. Reasons name a role, never a name or
    an amount.
    """
    if pay["pay_error"]:
        return []
    reasons: list[dict[str, str | None]] = []
    adults = pay["adults"]
    if no_rules:
        reasons.append({"reason": "no_rules", "role": None})
    elif not any(adult["state"] == "estimated" for adult in adults):
        reasons.extend(
            {"reason": adult["state"], "role": adult["role"]}
            for adult in adults
            if adult["state"] in UNKNOWN_PAY
        )
    if all(total is None for total in totals):
        reasons.append({"reason": "no_spending", "role": None})
    return reasons
