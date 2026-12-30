"""Upgrade a database holding sample data, one migration at a time.

Every row must come through each upgrade unchanged. A new migration adds its own
sample rows to SAMPLES; a migration that means to remove or change rows says so in
INTENDED_CHANGES.
"""

from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from psycopg import sql
from psycopg.rows import dict_row

Row = dict[str, Any]

ALEMBIC = Path(__file__).resolve().parents[4] / "alembic.ini"
NOW = datetime(2026, 1, 15, 9, 30, tzinfo=UTC)
LATER = NOW + timedelta(hours=8)
HOUSEHOLD = UUID("00000000-0000-4000-8000-000000000001")
ADMIN = UUID("00000000-0000-4000-8000-000000000002")
MEMBER = UUID("00000000-0000-4000-8000-000000000003")
SECOND_ADULT = UUID("00000000-0000-4000-8000-000000000004")
FOOD = UUID("00000000-0000-4000-8000-000000000005")
SESSION = {
    "user_id": ADMIN,
    "csrf_token": "sample-csrf",
    "created_at": NOW,
    "last_seen_at": NOW,
    "absolute_expires_at": LATER,
}
LINK_REQUEST = {"issuer": "https://idp.example.test", "created_at": NOW}
TRANSACTION = {
    "nonce": "sample-nonce",
    "code_verifier": "sample-verifier",
    "created_at": NOW,
    "expires_at": LATER,
}

# Rows added right after each migration, so the later ones have to carry them.
SAMPLES: dict[str, list[tuple[str, Row]]] = {
    "001_initial": [("schema_migrations", {"version": "sample", "applied_at": NOW})],
    "002_security_model": [
        ("household", {"id": HOUSEHOLD, "name": "Sample household"}),
        (
            "app_user",
            {
                "id": ADMIN,
                "username": "sample-admin",
                "password_hash": "sample-hash",
                "email": "admin@example.test",
                "email_verified": True,
                "is_admin": True,
                "household_id": HOUSEHOLD,
            },
        ),
        (
            "app_user",
            {
                "id": MEMBER,
                "username": "sample-member",
                "active": False,
                "must_change_password": True,
                "household_id": HOUSEHOLD,
            },
        ),
        (
            "oidc_identity",
            {"issuer": "https://idp.example.test", "subject": "1", "user_id": ADMIN},
        ),
        ("auth_session", {**SESSION, "id_hash": "session-002"}),
        (
            "auth_transaction",
            {**TRANSACTION, "id_hash": "002", "state": "002", "purpose": "login"},
        ),
        (
            "oidc_link_request",
            {**LINK_REQUEST, "id": uuid4(), "subject": "2", "expires_at": LATER},
        ),
        (
            "auth_rate_limit",
            {"bucket": "sample", "attempts": 3, "window_start": NOW},
        ),
        ("auth_bootstrap", {"id": 1}),
    ],
    "003_session_authentication_time": [
        (
            "auth_session",
            {**SESSION, "id_hash": "session-003", "authenticated_at": NOW},
        ),
    ],
    "004_link_requester": [
        (
            "auth_session",
            {
                **SESSION,
                "id_hash": "session-004",
                "authenticated_at": NOW,
                "auth_method": "local",
            },
        ),
        (
            "auth_transaction",
            {
                **TRANSACTION,
                "id_hash": "004",
                "state": "004",
                "purpose": "link",
                "requester_id": ADMIN,
            },
        ),
        (
            "oidc_link_request",
            {
                **LINK_REQUEST,
                "id": uuid4(),
                "subject": "3",
                "expires_at": LATER,
                "requester_id": MEMBER,
                "claimed_name": "Sample Member",
                "claimed_email": "member@example.test",
            },
        ),
    ],
    "005_household_profile": [
        (
            "household_profile",
            {
                "household_id": HOUSEHOLD,
                "name": "Alex Example",
                "birth_date": date(1984, 2, 29),
            },
        ),
    ],
    "006_profile_opened": [("profile_opened", {"user_id": ADMIN})],
    "007_second_adult": [
        (
            "second_adult",
            {
                "household_id": HOUSEHOLD,
                "id": SECOND_ADULT,
                "name": "Sam Sample",
                "birth_date": date(1992, 11, 3),
            },
        ),
    ],
    "008_adult_pay": [
        (
            "adult_pay",
            {
                "household_id": HOUSEHOLD,
                "year": 2027,
                "salary": Decimal("65000.00"),
                "schedule": "two_weeks",
                "payday": date(2027, 1, 8),
            },
        ),
        (
            "adult_pay",
            {
                "household_id": HOUSEHOLD,
                "second_adult_id": SECOND_ADULT,
                "year": 2026,
            },
        ),
        (
            "adult_pay",
            {
                "household_id": HOUSEHOLD,
                "year": 2026,
                "salary": Decimal("60000.00"),
                "schedule": "twice_a_month",
                "first_day": 15,
                "second_day": 31,
            },
        ),
    ],
    "009_spending": [
        ("spending_setup", {"household_id": HOUSEHOLD}),
        (
            "spending_category",
            {"household_id": HOUSEHOLD, "id": FOOD, "name": "Food"},
        ),
        (
            "spending_total",
            {
                "household_id": HOUSEHOLD,
                "category_id": FOOD,
                "month": date(2026, 1, 1),
                "amount": Decimal("1150.00"),
                "description": "Includes a birthday dinner",
            },
        ),
    ],
}

INTENDED_CHANGES = {
    ("004_link_requester", "auth_session"): (
        "Older sessions don't record how they signed in, so people sign in again."
    ),
}

# What a migration's downgrade must put back.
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


def revisions() -> list[str]:
    scripts = ScriptDirectory.from_config(Config(ALEMBIC))
    return [revision.revision for revision in scripts.walk_revisions()][::-1]


@pytest.fixture
def database(
    monkeypatch: pytest.MonkeyPatch, empty_database_url: str
) -> Iterator[psycopg.Connection[Row]]:
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    with psycopg.connect(
        empty_database_url, autocommit=True, row_factory=dict_row
    ) as opened:
        yield opened


def insert(database: psycopg.Connection[Row], table: str, row: Row) -> None:
    database.execute(
        sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(table),
            sql.SQL(", ").join(map(sql.Identifier, row)),
            sql.SQL(", ").join(sql.Placeholder() * len(row)),
        ),
        list(row.values()),
    )


def contents(database: psycopg.Connection[Row]) -> dict[str, list[Row]]:
    tables = database.execute(
        "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
    ).fetchall()
    return {
        table: database.execute(
            sql.SQL("SELECT * FROM {}").format(sql.Identifier(table))
        ).fetchall()
        for table in (row["tablename"] for row in tables)
        if table != "alembic_version"
    }


def lost_rows(
    before: dict[str, list[Row]], after: dict[str, list[Row]]
) -> dict[str, list[Row]]:
    """Return rows with no match after the upgrade. New columns are ignored."""
    lost: defaultdict[str, list[Row]] = defaultdict(list)
    for table, rows in before.items():
        remaining = list(after.get(table, []))
        for row in rows:
            match = next((r for r in remaining if row.items() <= r.items()), None)
            if match is None:
                lost[table].append(row)
            else:
                remaining.remove(match)
    return dict(lost)


def test_each_migration_keeps_existing_data(
    database: psycopg.Connection[Row],
) -> None:
    for revision in revisions():
        before = contents(database)
        command.upgrade(Config(ALEMBIC), revision)
        lost = lost_rows(before, contents(database))
        intended = {table for step, table in INTENDED_CHANGES if step == revision}
        assert set(lost) == intended, f"{revision} lost or changed {lost}"
        for table, row in SAMPLES.get(revision, []):
            insert(database, table, row)

    for table, rows in contents(database).items():
        assert rows, f"add a sample row for {table} to SAMPLES"
        for column in rows[0]:
            assert any(row[column] is not None for row in rows), (
                f"add a sample value for {table}.{column} to SAMPLES"
            )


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


@pytest.mark.parametrize(
    ("table", "details"),
    [
        ("household_profile", {"name": "text", "birth_date": "date"}),
        ("second_adult", {"id": "uuid", "name": "text", "birth_date": "date"}),
    ],
)
def test_n3_database_has_no_rules_for_the_profile_details(
    database: psycopg.Connection[Row], table: str, details: dict[str, str]
) -> None:
    """PostgreSQL can log the whole row when a rule is broken."""
    command.upgrade(Config(ALEMBIC), "head")
    columns, constraints, _ = schema(database)
    assert {
        row["column_name"]: (row["data_type"], row["is_nullable"])
        for row in columns
        if row["table_name"] == table
    } == {
        "household_id": ("uuid", "NO"),
        **{column: (data_type, "YES") for column, data_type in details.items()},
    }
    definitions = {
        row["definition"] for row in constraints if row["table_name"] == table
    }
    expected = {
        "PRIMARY KEY (household_id)",
        "FOREIGN KEY (household_id) REFERENCES household(id)",
        "NOT NULL household_id",
    }
    if table == "second_adult":
        expected.add("UNIQUE (household_id, id)")
    assert definitions == expected


def test_n3_database_has_no_rules_for_pay_details(
    database: psycopg.Connection[Row],
) -> None:
    command.upgrade(Config(ALEMBIC), "head")
    columns, constraints, _ = schema(database)
    pay_columns = {
        row["column_name"]: row for row in columns if row["table_name"] == "adult_pay"
    }
    assert {
        name: (row["data_type"], row["is_nullable"])
        for name, row in pay_columns.items()
    } == {
        "household_id": ("uuid", "NO"),
        "second_adult_id": ("uuid", "YES"),
        "year": ("smallint", "NO"),
        "salary": ("numeric", "YES"),
        "schedule": ("text", "YES"),
        "payday": ("date", "YES"),
        "first_day": ("smallint", "YES"),
        "second_day": ("smallint", "YES"),
    }
    assert pay_columns["salary"]["numeric_precision"] is None
    assert pay_columns["salary"]["numeric_scale"] is None
    assert {
        row["definition"] for row in constraints if row["table_name"] == "adult_pay"
    } == {
        "UNIQUE NULLS NOT DISTINCT (household_id, year, second_adult_id)",
        "FOREIGN KEY (household_id) REFERENCES household(id)",
        "FOREIGN KEY (household_id, second_adult_id) REFERENCES second_adult(household_id, id)",
        "NOT NULL household_id",
        "NOT NULL year",
    }


def test_n3_database_has_no_rules_for_spending_details(
    database: psycopg.Connection[Row],
) -> None:
    command.upgrade(Config(ALEMBIC), "head")
    columns, constraints, _ = schema(database)
    found = {
        (row["table_name"], row["column_name"]): (row["data_type"], row["is_nullable"])
        for row in columns
        if row["table_name"].startswith("spending_")
    }
    assert found == {
        ("spending_setup", "household_id"): ("uuid", "NO"),
        ("spending_category", "household_id"): ("uuid", "NO"),
        ("spending_category", "id"): ("uuid", "NO"),
        ("spending_category", "name"): ("text", "YES"),
        ("spending_total", "household_id"): ("uuid", "NO"),
        ("spending_total", "category_id"): ("uuid", "NO"),
        ("spending_total", "month"): ("date", "NO"),
        ("spending_total", "amount"): ("numeric", "YES"),
        ("spending_total", "description"): ("text", "YES"),
    }
    assert {
        (row["table_name"], row["definition"])
        for row in constraints
        if row["table_name"].startswith("spending_")
    } == {
        ("spending_setup", "PRIMARY KEY (household_id)"),
        ("spending_setup", "FOREIGN KEY (household_id) REFERENCES household(id)"),
        ("spending_setup", "NOT NULL household_id"),
        ("spending_category", "PRIMARY KEY (household_id, id)"),
        (
            "spending_category",
            "FOREIGN KEY (household_id) REFERENCES household(id)",
        ),
        ("spending_category", "NOT NULL household_id"),
        ("spending_category", "NOT NULL id"),
        ("spending_total", "PRIMARY KEY (household_id, category_id, month)"),
        (
            "spending_total",
            "FOREIGN KEY (household_id, category_id) REFERENCES spending_category(household_id, id)",
        ),
        ("spending_total", "NOT NULL household_id"),
        ("spending_total", "NOT NULL category_id"),
        ("spending_total", "NOT NULL month"),
    }


def test_lost_rows_notices_each_kind_of_loss() -> None:
    row = {"id": 1, "amount": "10.00"}
    before = {"debt": [row]}
    assert lost_rows(before, {"debt": [{**row, "note": None}]}) == {}
    damaged: list[dict[str, list[Row]]] = [
        {},
        {"debt": []},
        {"debt": [{"id": 1}]},
        {"debt": [{"id": 1, "amount": "10"}]},
    ]
    for after in damaged:
        assert lost_rows(before, after) == {"debt": [row]}
    assert lost_rows({"debt": [row, row]}, before) == {"debt": [row]}
