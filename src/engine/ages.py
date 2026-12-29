"""Work out ages from whole dates."""

from datetime import date


def age_on(birth_date: date, on: date) -> int:
    """Return the age in whole years on a date.

    Someone born on February 29 turns a year older on March 1 in other years.
    """
    before_birthday = (on.month, on.day) < (birth_date.month, birth_date.day)
    return on.year - birth_date.year - before_birthday
