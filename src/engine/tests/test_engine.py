from decimal import Decimal

import pytest

from engine import as_money


def test_money_is_decimal() -> None:
    assert as_money("12.34") == Decimal("12.34")


def test_float_money_is_rejected() -> None:
    with pytest.raises(TypeError):
        as_money(12.34)  # type: ignore[arg-type]
