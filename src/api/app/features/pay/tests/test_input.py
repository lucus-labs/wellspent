import json
from decimal import Decimal
from time import monotonic
from typing import Any

import pytest
from fastapi import HTTPException

from app.features.pay.input import read_pay

WEEKLY = {
    "no_salary": False,
    "salary": "$65,000",
    "schedule": "weekly",
    "payday": "2027-01-08",
    "days": [],
}
NO_SALARY: dict[str, Any] = {
    "no_salary": True,
    "salary": None,
    "schedule": None,
    "payday": None,
    "days": [],
}


@pytest.mark.parametrize(
    ("salary", "amount"),
    [
        ("$0.01", "0.01"),
        (".50", "0.50"),
        ("$.5", "0.50"),
        ("65000.", "65000"),
        ("9999999.99", "9999999.99"),
        ("$9,999,999.99", "9999999.99"),
        ("65,000", "65000"),
        (" $65,000 ", "65000"),
    ],
)
def test_f21_n9_read_salary_exactly(salary, amount):
    assert read_pay(
        json.dumps({**WEEKLY, "salary": salary}).encode(), 2027
    ).salary == Decimal(amount)


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"salary": None}, "salary_missing"),
        ({"salary": "  "}, "salary_missing"),
        *[({"salary": value}, "salary_zero") for value in ("0", "$0.00", ".00")],
        *[
            ({"salary": value}, "salary_invalid")
            for value in (
                "10,000,000",
                "1.234",
                "65,00",
                "1,0000",
                "$ 65",
                ".",
                "$",
                "-5",
                "1e5",
                "６５",
                "٦٥",
                "9" * 21,
                "0" * 19 + "x",
            )
        ],
        ({"schedule": None}, "schedule_missing"),
        ({"schedule": "yearly"}, "schedule_invalid"),
        ({"payday": None}, "payday_missing"),
        ({"payday": "2027-02-30"}, "payday_invalid"),
        ({"payday": "2027-13-01"}, "payday_invalid"),
        ({"payday": "2026-01-08"}, "payday_outside_year"),
        *[
            ({"schedule": "twice_a_month", "payday": None, "days": pair}, "days_clash")
            for pair in ((29, 30), (28, 31), (15, 15))
        ],
        *[
            ({"schedule": "monthly", "payday": None, "days": [day]}, "day_invalid")
            for day in (0, 32)
        ],
        ({"schedule": "monthly", "payday": None}, "day_missing"),
        ({"schedule": "monthly", "payday": None, "days": [1, 2, 3]}, "invalid_request"),
        *[
            ({"no_salary": value}, "invalid_request")
            for value in ("yes", 1, None, True)
        ],
        *[({"salary": value}, "invalid_request") for value in (65000, True, 1.5)],
        ({"schedule": 1}, "invalid_request"),
        ({"payday": 20270108}, "invalid_request"),
        *[
            ({"days": value}, "invalid_request")
            for value in ("15", ["15"], [True], [15.0])
        ],
    ],
)
def test_f7_f21_f22_f23_refusals_are_fixed_codes(changes, code):
    with pytest.raises(HTTPException) as error:
        read_pay(json.dumps({**WEEKLY, **changes}).encode(), 2027)
    assert (error.value.status_code, error.value.detail) == (422, code)


@pytest.mark.parametrize(
    "body",
    [
        b"{",
        b"null",
        b"[]",
        b"{}",
        json.dumps({**WEEKLY, "extra": 1}).encode(),
        b'{"no_salary":true,' + json.dumps(NO_SALARY).encode()[1:],
    ],
)
def test_f23_wrong_objects_and_duplicate_keys_are_refused(body):
    with pytest.raises(HTTPException) as error:
        read_pay(body, 2027)
    assert error.value.detail == "invalid_request"


@pytest.mark.parametrize("length", [20, 100_000])
def test_f21_long_near_matches_are_refused_promptly(length):
    body = json.dumps({**WEEKLY, "salary": "9" * (length - 1) + "x"}).encode()
    start = monotonic()
    with pytest.raises(HTTPException) as error:
        read_pay(body, 2027)
    assert error.value.detail == "salary_invalid"
    assert monotonic() - start < 1
