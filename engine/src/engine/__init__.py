"""Pure Python projection engine for wellspent."""

from decimal import Decimal


def as_money(value: str | int | Decimal) -> Decimal:
    """Create a monetary value without allowing binary floating-point input."""
    if isinstance(value, float):
        raise TypeError("Money values must not use floats")
    return Decimal(str(value))
