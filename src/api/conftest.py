"""Give each test that needs PostgreSQL a database of its own.

Running every migration for each test is slow, so they run once into a template that
each test's database is copied from.
"""

import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

ALEMBIC = Path(__file__).resolve().parent / "alembic.ini"


def pytest_configure(config: pytest.Config) -> None:
    """Take the password out of TEST_DATABASE_URL, so a failing test can't print it.

    PostgreSQL's client library reads it from a private file instead. This runs before
    pytest-xdist starts its workers, so they get both settings from here.
    """
    address = os.getenv("TEST_DATABASE_URL")
    if not address:
        return
    try:
        url = make_url(address)
    except (ArgumentError, ValueError):
        url = None
    # The only @ allowed is the one that ends the user and password. Any other means that
    # part of the password was read as the host or database name.
    misplaced = url is not None and (
        address.count("@") > (url.username is not None)
        or any("password" in key.lower() for key in url.query)
    )
    # Raised out here because the original error can include part of the password.
    if url is None or misplaced:
        del address, url  # --showlocals would print them.
        raise pytest.UsageError(
            "TEST_DATABASE_URL must look like postgresql://user:password@host:port/name,"
            " with special characters in the password encoded, such as %40 for @"
        )
    # PGPASSWORD would be used instead of the file, so it can't stay set.
    inherited = os.environ.pop("PGPASSWORD", None)
    password = url.password or inherited
    if not password:
        return

    file, name = tempfile.mkstemp(prefix="wellspent_test_")
    config.add_cleanup(lambda: Path(name).unlink(missing_ok=True))
    with open(file, "w", encoding="utf-8") as passwords:
        escaped = password.replace("\\", r"\\").replace(":", r"\:")
        passwords.write(f"*:*:*:*:{escaped}\n")
    os.environ["PGPASSFILE"] = name
    os.environ["TEST_DATABASE_URL"] = url._replace(password=None).render_as_string()


@contextmanager
def temporary_database(server: str, template: str) -> Iterator[str]:
    """Copy a database, yield the copy's name, then delete it."""
    name = f"wellspent_test_{uuid4().hex}"
    create = sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
        sql.Identifier(name), sql.Identifier(template)
    )
    # FORCE closes any connection that a failed test left open.
    drop = sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
        sql.Identifier(name)
    )
    try:
        run(server, create)
        yield name
    finally:
        try:
            run(server, drop)
        except KeyboardInterrupt:
            # Ctrl-C cancels the command, so delete it before stopping.
            run(server, drop)
            raise


def run(server: str, statement: sql.Composed) -> None:
    with psycopg.connect(server, autocommit=True) as connection:
        connection.execute(statement)


def url_for(server: str, name: str) -> str:
    return make_url(server).set(database=name).render_as_string()


@pytest.fixture(scope="session")
def database_server() -> str:
    server = os.getenv("TEST_DATABASE_URL")
    if not server:
        pytest.skip("Set TEST_DATABASE_URL to run the tests that need PostgreSQL")
    return server


@pytest.fixture(scope="session")
def migrated_template(database_server: str) -> Iterator[str]:
    """The template's name. No test may connect to it, or copying it fails."""
    with temporary_database(database_server, "template0") as name:
        with pytest.MonkeyPatch.context() as patch:
            patch.delenv("DATABASE_URL_FILE", raising=False)
            patch.setenv("DATABASE_URL", url_for(database_server, name))
            command.upgrade(Config(ALEMBIC), "head")
        yield name


@pytest.fixture
def database_url(database_server: str, migrated_template: str) -> Iterator[str]:
    """A new database for this test only, with every migration already run."""
    with temporary_database(database_server, migrated_template) as name:
        yield url_for(database_server, name)


@pytest.fixture
def empty_database_url(database_server: str) -> Iterator[str]:
    """A new database for this test only, for tests that run the migrations."""
    with temporary_database(database_server, "template0") as name:
        yield url_for(database_server, name)
