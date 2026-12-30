from datetime import date
from decimal import Decimal
from itertools import pairwise

import pytest

from engine.paydays import full_pay, paydays


@pytest.mark.parametrize(
    ("schedule", "anchor", "first", "last", "count"),
    [
        ("weekly", date(2026, 6, 18), date(2026, 1, 1), date(2026, 12, 31), 53),
        ("weekly", date(2027, 6, 17), date(2027, 1, 7), date(2027, 12, 30), 52),
        ("two_weeks", date(2026, 6, 18), date(2026, 1, 1), date(2026, 12, 31), 27),
        ("two_weeks", date(2027, 6, 25), date(2027, 1, 8), date(2027, 12, 24), 26),
    ],
)
def test_f6_paydays_repeat_before_and_after_anchor(
    schedule, anchor, first, last, count
):
    dates = paydays(anchor.year, schedule, anchor, ())
    assert (dates[0], dates[-1], len(dates)) == (first, last, count)
    assert anchor in dates
    assert {(following - current).days for current, following in pairwise(dates)} == {
        7 if schedule == "weekly" else 14
    }


def test_f7_short_months_and_order():
    dates = paydays(2027, "monthly", None, (31,))
    assert [day.day for day in dates] == [
        31,
        28,
        31,
        30,
        31,
        30,
        31,
        31,
        30,
        31,
        30,
        31,
    ]
    dates = paydays(2027, "twice_a_month", None, (31, 1))
    assert dates[2:4] == (date(2027, 2, 1), date(2027, 2, 28))
    with pytest.raises(ValueError, match="must be distinct"):
        paydays(2027, "twice_a_month", None, (28, 31))


def test_f10_n9_full_pay_rounds_half_up_and_refuses_float():
    assert full_pay(Decimal(65000), 26) == Decimal("2500.00")
    assert full_pay(Decimal(65000), 27) == Decimal("2407.41")
    assert full_pay(Decimal("12.06"), 12) == Decimal("1.01")
    with pytest.raises(TypeError, match="must not use floats"):
        full_pay(65000.0, 26)  # type: ignore[arg-type]
