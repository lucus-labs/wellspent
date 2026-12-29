"""F17: ages in whole years. The expected ages were worked out by hand."""

from datetime import date

import pytest

from engine.ages import age_on


@pytest.mark.parametrize(
    ("birth_date", "on", "age"),
    [
        # Born June 15, 1985. The 42nd birthday is June 15, 2027.
        pytest.param(date(1985, 6, 15), date(2027, 6, 14), 41, id="day-before"),
        pytest.param(date(1985, 6, 15), date(2027, 6, 15), 42, id="birthday"),
        pytest.param(date(1985, 6, 15), date(2027, 6, 16), 42, id="day-after"),
        # An earlier month with a later day, and the other way around.
        pytest.param(date(1985, 6, 15), date(2027, 5, 31), 41, id="month-before"),
        pytest.param(date(1985, 6, 15), date(2027, 7, 1), 42, id="month-after"),
        # Born February 29, 2000. 2027 has no February 29, and 2028 does.
        pytest.param(date(2000, 2, 29), date(2027, 2, 28), 26, id="feb-28-2027"),
        pytest.param(date(2000, 2, 29), date(2027, 3, 1), 27, id="mar-1-2027"),
        pytest.param(date(2000, 2, 29), date(2028, 2, 28), 27, id="feb-28-2028"),
        pytest.param(date(2000, 2, 29), date(2028, 2, 29), 28, id="feb-29-2028"),
        pytest.param(date(2027, 7, 1), date(2027, 7, 1), 0, id="born-today"),
    ],
)
def test_f17_age_in_whole_years(birth_date: date, on: date, age: int) -> None:
    assert age_on(birth_date, on) == age
