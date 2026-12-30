from datetime import date
from decimal import Decimal

import pytest

from engine.pay import SavedPay, adult_year

TODAY = date(2027, 1, 8)
SALARY = SavedPay(Decimal(65000), "two_weeks", TODAY)


@pytest.mark.parametrize(
    ("saved", "birth_date", "rules", "state", "note"),
    [
        (None, None, None, "not_entered", "unknown"),
        (SavedPay(None, None), date(1960, 1, 1), None, "no_salary", None),
        (SavedPay(None, None), date(1957, 1, 1), True, "no_salary", "out_of_range"),
        (SALARY, date(2009, 1, 2), True, "out_of_range", "out_of_range"),
        (SALARY, date(2009, 12, 31), True, "out_of_range", "out_of_range"),
        (SALARY, date(1957, 1, 1), True, "out_of_range", "out_of_range"),
        (SALARY, date(1957, 12, 31), None, "out_of_range", "out_of_range"),
        (SALARY, None, None, "no_rules", "unknown"),
        (SALARY, date(2009, 1, 1), True, "estimated", None),
        (SALARY, date(1958, 1, 1), True, "estimated", None),
    ],
)
def test_f2_f4_f16_f17_state_precedence(saved, birth_date, rules, state, note):
    result = adult_year(2027, saved, birth_date, rules, TODAY)
    assert (result.state, result.age_note) == (state, note)
    assert (result.estimate is not None) == (state == "estimated")


def test_f9_f10_f12_totals_add_rounded_pay_and_use_payday_month():
    first = date(2026, 1, 1)
    estimate = adult_year(
        2026, SavedPay(Decimal(65000), "two_weeks", first), None, True, first
    ).estimate
    assert estimate is not None
    assert estimate.count == 27
    assert estimate.pays[-1].payday == date(2026, 12, 31)
    assert [pay.arrived for pay in estimate.pays] == [True] + [False] * 26
    assert {pay.full for pay in estimate.pays} == {Decimal("2407.41")}
    assert len(estimate.months) == 12
    for month in estimate.months:
        assert month.full == sum(
            pay.full for pay in estimate.pays if pay.payday.month == month.month
        )
    assert estimate.year_total.full == Decimal("65000.07")
