"""Run every migration up, down and up again on an empty database."""

import psycopg
from alembic import command
from alembic.config import Config
from app.modules.migrations.tests.test_migration_data import (
    ALEMBIC,
    Row,
    revisions,
)

COLUMNS = """
    SELECT table_name, column_name, data_type, numeric_precision, numeric_scale,
           is_nullable, column_default
    FROM information_schema.columns
    WHERE table_schema = current_schema() AND table_name <> 'alembic_version'
    ORDER BY table_name, column_name
"""
CONSTRAINTS = """
    SELECT conrelid::regclass::text AS table_name, conname,
           pg_get_constraintdef(oid) AS definition
    FROM pg_constraint
    WHERE connamespace = current_schema()::regnamespace
      AND conrelid <> 'alembic_version'::regclass
    ORDER BY table_name, conname
"""
INDEXES = """
    SELECT indexname, indexdef FROM pg_indexes
    WHERE schemaname = current_schema() AND tablename <> 'alembic_version'
    ORDER BY indexname
"""


def schema(database: psycopg.Connection[Row]) -> list[list[Row]]:
    return [
        database.execute(query).fetchall() for query in (COLUMNS, CONSTRAINTS, INDEXES)
    ]


def test_every_migration_runs_up_down_and_up_again(
    database: psycopg.Connection[Row],
) -> None:
    config = Config(ALEMBIC)
    steps = revisions()
    expected = {}
    for revision in steps:
        command.upgrade(config, revision)
        expected[revision] = schema(database)

    for revision in reversed(steps[:-1]):
        command.downgrade(config, revision)
        assert schema(database) == expected[revision], f"not undone to {revision}"
    command.downgrade(config, "base")
    assert schema(database) == [[], [], []]

    command.upgrade(config, "head")
    assert schema(database) == expected[steps[-1]]
