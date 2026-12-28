"""A failed query must not put the values it was given in the API's log."""

import os
import traceback
from uuid import uuid4

import pytest

from app.modules.database import DatabaseError, run_query


@pytest.fixture(autouse=True)
def database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests")
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    monkeypatch.setenv("DATABASE_URL", url)


def test_failed_query_hides_the_values() -> None:
    table = f"shared_test_{uuid4().hex}"
    run_query(f"CREATE TABLE {table} (name text, age int CHECK (age > 0))")
    try:
        with pytest.raises(DatabaseError) as failure:
            run_query(f"INSERT INTO {table} VALUES (%s, %s)", ("Robin Example", -7))
    finally:
        run_query(f"DROP TABLE {table}")
    # Starlette logs the attached context even after "raise ... from None".
    assert failure.value.__context__ is None
    logged = "".join(traceback.format_exception(failure.value))
    assert "CheckViolation (23514)" in logged
    assert "Failing row" not in logged


def test_rows_come_back_by_column_name() -> None:
    assert run_query("SELECT %s::int AS answer", (42,)) == [{"answer": 42}]
