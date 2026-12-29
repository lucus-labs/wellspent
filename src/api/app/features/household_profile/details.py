"""Read and check the details someone sends.

A refusal is one of a few fixed codes, which the page turns into a message. It never
holds what was sent.
"""

import json
import re
import unicodedata
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException

# Wellspent covers Alberta only for now, so "today" is Alberta's date.
ALBERTA = ZoneInfo("America/Edmonton")
MAX_NAME_LENGTH = 100
UUID_FORM = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def refusal(code: str) -> HTTPException:
    return HTTPException(status_code=422, detail=code)


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return now().astimezone(ALBERTA).date()


def read_details(body: bytes) -> tuple[str | None, date | None]:
    """Return the name and birth date to save, or refuse the request."""
    return check_details(read_fields(body, {"name", "birth_date"}))


def read_new_adult(body: bytes) -> tuple[UUID, str | None, date | None]:
    """Return the id, name and birth date to add, or refuse the request."""
    sent = read_fields(body, {"id", "name", "birth_date"})
    return check_id(sent["id"]), *check_details(sent)


def read_fields(body: bytes, fields: set[str]) -> dict[str, Any]:
    """Return what was sent if it has exactly these fields."""
    sent = parse_json(body)
    if not isinstance(sent, dict) or sent.keys() != fields:
        raise refusal("invalid_request")
    return sent


def check_details(sent: dict[str, Any]) -> tuple[str | None, date | None]:
    # The birth date goes first, because its code is the answer when both are wrong.
    birth_date = check_birth_date(sent["birth_date"])
    return check_name(sent["name"]), birth_date


def check_id(value: Any) -> UUID:
    # Python also reads other ways of writing a UUID, such as with braces.
    if not isinstance(value, str) or not re.fullmatch(UUID_FORM, value):
        raise refusal("invalid_request")
    return UUID(value)


def parse_json(body: bytes) -> Any:
    """Return None if the body isn't JSON that can be read."""
    try:
        return json.loads(body)
    except (ValueError, RecursionError):
        return None


def check_name(value: Any) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise refusal("invalid_request")
    # This removes every kind of space, including tabs and non-breaking spaces.
    name = value.strip()
    if len(name) > MAX_NAME_LENGTH:
        raise refusal("name_too_long")
    # Control characters, and halves of a broken character pair.
    if any(unicodedata.category(character) in {"Cc", "Cs"} for character in name):
        raise refusal("name_not_accepted")
    return name or None


def check_birth_date(value: Any) -> date | None:
    if value is None:
        return None
    birth_date = parse_date(value)
    if birth_date is None:
        raise refusal("birth_date_not_real")
    if birth_date > today():
        raise refusal("birth_date_in_future")
    return birth_date


def parse_date(value: Any) -> date | None:
    """Return None unless the value is a real date written as YYYY-MM-DD."""
    # Python also reads other ways of writing a date, such as 19850615.
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
