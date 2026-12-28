"""Check the name and birth date someone enters about themselves."""

import re
import unicodedata
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

# Wellspent covers Alberta only for now, so "today" is Alberta's date.
ALBERTA = ZoneInfo("America/Edmonton")
MAX_NAME_LENGTH = 100
EARLIEST_BIRTH_YEAR = 1900


def today() -> date:
    return datetime.now(ALBERTA).date()


def clean_name(value: Any) -> str:
    typed = value if isinstance(value, str) else ""
    # PostgreSQL can't store some of these characters, and none belong in a name.
    printable = "".join(
        " " if unicodedata.category(character) in {"Cc", "Cs"} else character
        for character in typed
    )
    name = " ".join(printable.split())
    if not name:
        raise ValueError("Enter your name.")
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f"Use {MAX_NAME_LENGTH} characters or fewer for your name.")
    return name


def parse_birth_date(value: Any) -> date:
    unreal = "That isn’t a real date. Check the day, and use four digits for the year."
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}(-[0-9]{2}){2}", value):
        raise ValueError(unreal)
    try:
        birth_date = date.fromisoformat(value)
    except ValueError:
        raise ValueError(unreal) from None
    if birth_date > today():
        raise ValueError("Your birth date can’t be in the future.")
    if birth_date.year < EARLIEST_BIRTH_YEAR:
        raise ValueError(f"Enter a year from {EARLIEST_BIRTH_YEAR} on.")
    return birth_date


def age_on(day: date, birth_date: date) -> int:
    had_birthday = (day.month, day.day) >= (birth_date.month, birth_date.day)
    return day.year - birth_date.year - (not had_birthday)
