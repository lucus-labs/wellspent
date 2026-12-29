"""The database access that features share."""

from collections.abc import Sequence
from typing import Any, LiteralString

import psycopg
from psycopg.rows import dict_row

from app.config import config_value


class DatabaseError(Exception):
    """A query failed. The message never holds the values that were sent."""


def run_query(
    statement: LiteralString, parameters: Sequence[Any] = ()
) -> list[dict[str, Any]]:
    """Run one statement in its own transaction and return its rows, if any.

    Write values as %s in the statement and pass them in parameters.
    """
    try:
        with psycopg.connect(
            config_value("DATABASE_URL") or "", row_factory=dict_row
        ) as connection:
            cursor = connection.execute(statement, parameters)
            return cursor.fetchall() if cursor.description else []
    except psycopg.Error as error:
        problem = f"{type(error).__name__} ({error.sqlstate or 'no SQLSTATE'})"
    # Raised out here so the original error isn't attached. PostgreSQL puts the
    # failing row in its message, and the server would log both.
    raise DatabaseError(problem)
