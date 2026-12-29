"""Give each test that needs PostgreSQL a database of its own.

Running every migration for each test is slow, so they run once into a template that
each test's database is copied from.
"""

import os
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

ALEMBIC = Path(__file__).resolve().parent / "alembic.ini"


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
    return make_url(server).set(database=name).render_as_string(hide_password=False)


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
