"""Read a spending total without echoing rejected values."""

import json
import re
import unicodedata
from decimal import Decimal
from typing import Any

from fastapi import HTTPException

FIELDS = {"amount", "description"}
MAX_DESCRIPTION_LENGTH = 200
MAX_AMOUNT = Decimal("999999.99")
AMOUNT = re.compile(
    r"\$?(?:(?:[0-9]{1,6}|[0-9]{1,3}(?:,[0-9]{3}){1,2})(?:\.[0-9]{1,2})?|\.[0-9]{1,2})"
)


def refuse(code: str) -> HTTPException:
    return HTTPException(status_code=422, detail=code)


def unique_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("Repeated field")
        fields[key] = value
    return fields


def read_amount(value: str) -> Decimal:
    # Only a value with nothing in it is missing. Anything else must match as sent, so
    # space or a line break around or inside an amount is refused, never trimmed away.
    if not value.strip():
        raise refuse("amount_missing")
    if len(value) > 20 or not AMOUNT.fullmatch(value):
        raise refuse("amount_invalid")
    amount = Decimal(value.removeprefix("$").replace(",", ""))
    if amount > MAX_AMOUNT:
        raise refuse("amount_invalid")
    return amount


def read_description(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if len(text) > MAX_DESCRIPTION_LENGTH:
        raise refuse("description_too_long")
    # Control characters, and halves of a broken character pair.
    if any(unicodedata.category(character) in {"Cc", "Cs"} for character in text):
        raise refuse("description_not_accepted")
    return text or None


def read_total(body: bytes) -> tuple[Decimal, str | None]:
    """Return the amount and description to save, or refuse the request."""
    try:
        fields = json.loads(
            body,
            object_pairs_hook=unique_fields,
            parse_float=lambda _: object(),
            parse_constant=lambda _: object(),
        )
    except (ValueError, RecursionError):
        raise refuse("invalid_request") from None
    if type(fields) is not dict or fields.keys() != FIELDS:
        raise refuse("invalid_request")
    amount, description = fields["amount"], fields["description"]
    if type(amount) is not str or (
        description is not None and type(description) is not str
    ):
        raise refuse("invalid_request")
    # The amount is checked first, so its refusal is the answer when both are wrong.
    return read_amount(amount), read_description(description)
