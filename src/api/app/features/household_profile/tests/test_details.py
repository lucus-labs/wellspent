"""Check what the API accepts, without a database."""

import json
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.features.household_profile import details

ADULT_ID = "0b9f1c52-6d3e-4a87-9c14-2f5e8d7a6b30"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(details, "now", lambda: datetime(2027, 7, 1, 18, 0, tzinfo=UTC))


def read(name: Any = None, birth_date: Any = None) -> tuple[str | None, date | None]:
    return details.read_details(
        json.dumps({"name": name, "birth_date": birth_date}).encode()
    )


def refused_code(body: bytes) -> str:
    """Return the code for a body, which is the same when adding a second adult."""
    codes = []
    adding = body.replace(b"{", b'{"id": "%s", ' % ADULT_ID.encode(), 1)
    for read_body, sent in (
        (details.read_details, body),
        (details.read_new_adult, adding),
    ):
        with pytest.raises(HTTPException) as refused:
            read_body(sent)
        assert refused.value.status_code == 422
        # Nothing is attached that could carry the details into a log.
        assert refused.value.__context__ is None
        codes.append(refused.value.detail)
    assert codes[0] == codes[1]
    return codes[0]


@pytest.mark.parametrize(
    ("typed", "saved"),
    [
        ("  Alex Example\t", "Alex Example"),
        ("Alex  van  Example", "Alex  van  Example"),
        ("Zoë O’Neil-李", "Zoë O’Neil-李"),
        ("\U0001f600", "\U0001f600"),
        ("x" * 100, "x" * 100),
        (f"  {'x' * 100}  ", "x" * 100),
    ],
)
def test_name_is_saved_as_typed_without_outer_spaces(typed: str, saved: str) -> None:
    assert read(name=typed) == (saved, None)


@pytest.mark.parametrize("blank", ["", "   ", "\u00a0\u00a0", "\t\t", " \t\u00a0\n"])
def test_f7_name_of_only_spaces_is_missing(blank: str) -> None:
    assert read(name=blank) == (None, None)


@pytest.mark.parametrize(
    ("name", "code"),
    [
        ("x" * 101, "name_too_long"),
        ("\x00" * 101, "name_too_long"),
        ("Al\x00ex", "name_not_accepted"),
        ("Al\nex", "name_not_accepted"),
        ("Al\x7fex", "name_not_accepted"),
        ("Alex\ud83d", "name_not_accepted"),
        (7, "invalid_request"),
        (True, "invalid_request"),
        (["Alex"], "invalid_request"),
    ],
)
def test_name_that_cannot_be_saved_is_refused(name: Any, code: str) -> None:
    body = json.dumps({"name": name, "birth_date": None}).encode()
    assert refused_code(body) == code


@pytest.mark.parametrize("value", ["2028-02-29", "2027-07-02"])
def test_f11_later_dates_are_refused(value: str) -> None:
    body = json.dumps({"name": None, "birth_date": value}).encode()
    assert refused_code(body) == "birth_date_in_future"


@pytest.mark.parametrize("value", ["2024-02-29", "2027-07-01", "0001-01-01"])
def test_real_dates_and_unlikely_ages_are_accepted(value: str) -> None:
    assert read(birth_date=value) == (None, date.fromisoformat(value))


@pytest.mark.parametrize(
    "value",
    [
        "2027-02-30",
        "2027-02-29",
        "1985-13-01",
        "1985-06-00",
        "0000-01-01",
        "85-06-15",
        "1985-6-15",
        "19850615",
        "1985-W24-6",
        "1985-06-15T00:00:00",
        "1985-06-15\n",
        " 1985-06-15",
        "-985-06-15",
        # The same date in Arabic-Indic and in fullwidth digits.
        "١٩٨٥-٠٦-١٥",
        "１９８５-０６-１５",
        "",
        "Alex",
        19850615,
        1985.5,
        False,
        ["1985-06-15"],
        {"year": 1985},
    ],
)
def test_f10_anything_but_a_real_date_is_refused(value: Any) -> None:
    body = json.dumps({"name": None, "birth_date": value}).encode()
    assert refused_code(body) == "birth_date_not_real"


@pytest.mark.parametrize("name", ["x" * 101, "\x00", 7])
def test_birth_date_code_comes_first_when_both_are_wrong(name: Any) -> None:
    body = json.dumps({"name": name, "birth_date": "2027-02-30"}).encode()
    assert refused_code(body) == "birth_date_not_real"


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"", id="empty"),
        pytest.param(b'{"name": "Alex", "birth_date":', id="cut-off"),
        pytest.param(b"name=Alex&birth_date=1985-06-15", id="form"),
        pytest.param(b'{"name": "Al\xffex", "birth_date": null}', id="invalid-utf-8"),
        pytest.param(b"[" * 200_000, id="deeply-nested"),
        pytest.param(b'{"a":' * 200_000, id="deeply-nested-objects"),
        pytest.param(b'{"name": ' + b"9" * 5000 + b"}", id="very-long-number"),
        pytest.param(b"null", id="null"),
        pytest.param(b"NaN", id="nan"),
        pytest.param(b'"Alex"', id="text"),
        pytest.param(b'["name", "birth_date"]', id="list"),
        pytest.param(b"{}", id="no-fields"),
        pytest.param(b'{"name": "Alex"}', id="no-birth-date"),
        pytest.param(b'{"birth_date": null}', id="no-name"),
        pytest.param(b'{"name": null, "birth_date": null, "age": 4}', id="extra"),
        pytest.param(b'{"name": NaN, "birth_date": null}', id="nan-name"),
        pytest.param(b'{"name": 1e999, "birth_date": null}', id="huge-name"),
    ],
)
def test_n4_body_with_the_wrong_shape_is_refused(body: bytes) -> None:
    assert refused_code(body) == "invalid_request"


def test_f6_new_adult_is_read_with_the_same_rules() -> None:
    body = {"id": ADULT_ID, "name": "  Sam  Sample\t", "birth_date": "1992-11-03"}
    assert details.read_new_adult(json.dumps(body).encode()) == (
        UUID(ADULT_ID),
        "Sam  Sample",
        date(1992, 11, 3),
    )


def test_last_of_two_identical_keys_is_used() -> None:
    body = b'{"name": "Alex", "name": "Robin", "birth_date": null}'
    assert details.read_details(body) == ("Robin", None)


@pytest.mark.parametrize(
    ("utc", "alberta"),
    [
        (datetime(2027, 7, 1, 5, 59, tzinfo=UTC), date(2027, 6, 30)),
        (datetime(2027, 7, 1, 6, 0, tzinfo=UTC), date(2027, 7, 1)),
    ],
)
def test_f11_today_is_the_date_in_alberta(
    monkeypatch: pytest.MonkeyPatch, utc: datetime, alberta: date
) -> None:
    monkeypatch.setattr(details, "now", lambda: utc)
    assert details.today() == alberta
