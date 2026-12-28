from datetime import date

import pytest

from app.features.setup import about_you


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(about_you, "today", lambda: date(2026, 3, 10))


def test_name_is_tidied() -> None:
    assert about_you.clean_name("  Robin \t\x00 Example\ud800 ") == "Robin Example"
    assert about_you.clean_name("Zoë O’Neil-李") == "Zoë O’Neil-李"
    assert about_you.clean_name("x" * 100) == "x" * 100


@pytest.mark.parametrize("name", [None, 7, ["Robin"], "", "   ", "\x00", "x" * 101])
def test_unusable_name_is_refused(name: object) -> None:
    with pytest.raises(ValueError, match="name"):
        about_you.clean_name(name)


@pytest.mark.parametrize("value", ["2024-02-29", "2026-03-10", "1900-01-01"])
def test_real_birth_date_is_accepted(value: str) -> None:
    assert about_you.parse_birth_date(value).isoformat() == value


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("2023-02-29", "real date"),
        ("1985-04-31", "real date"),
        ("85-04-12", "real date"),
        ("19850412", "real date"),
        ("1985-W15-5", "real date"),
        ("", "real date"),
        (None, "real date"),
        (19850412, "real date"),
        ("2026-03-11", "future"),
        ("1899-12-31", "1900"),
    ],
)
def test_impossible_birth_date_is_refused(value: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        about_you.parse_birth_date(value)


@pytest.mark.parametrize(
    ("day", "age"),
    [
        (date(2026, 2, 28), 41),
        (date(2026, 3, 1), 42),
        (date(2028, 2, 28), 43),
        (date(2028, 2, 29), 44),
    ],
)
def test_age_changes_on_the_birthday(day: date, age: int) -> None:
    assert about_you.age_on(day, date(1984, 2, 29)) == age
