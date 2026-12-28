"""Upgrade a database holding sample data, one migration at a time.

Every row must come through each upgrade unchanged. A new migration adds its own
sample rows to SAMPLES; a migration that means to remove or change rows says so in
INTENDED_CHANGES.
"""

import os
from collections import defaultdict
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit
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

ALEX, SAM, CONDO, RRSP, JOINT, PAY, MORTGAGE, DB_PLAN = (
    UUID(f"00000000-0000-4000-8000-0000000001{n:02}") for n in range(8)
)
OWNED = {"household_id": HOUSEHOLD}
AS_OF = {**OWNED, "as_of": date(2026, 1, 1)}
TODAY = {"dollars": "today", "dollars_year": 2026}
CPI = {"inflation_pct": 100, "extra_growth_pct": 0}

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
    "005_household_facts": [
        (
            "person",
            {
                **OWNED,
                "id": ALEX,
                "name": "Alex Sample",
                "role": "primary",
                "birth_date": date(1980, 3, 1),
                "residence_years": 27,
                "residence_as_of": date(2026, 1, 1),
            },
        ),
        (
            "person",
            {
                **OWNED,
                "id": SAM,
                "name": "Sam Sample",
                "role": "spouse",
                "birth_date": date(1982, 9, 1),
            },
        ),
        (
            "cpp_earnings",
            {
                **OWNED,
                "person_id": ALEX,
                "year": 2025,
                "pensionable_earnings": Decimal("60000.00"),
            },
        ),
        (
            "contribution_room",
            {**AS_OF, "person_id": ALEX, "plan": "rrsp", "room": Decimal("12000.00")},
        ),
        (
            "account",
            {
                **OWNED,
                "id": RRSP,
                "name": "Alex RRSP",
                "type": "rrsp",
                "owner_id": ALEX,
            },
        ),
        (
            "account",
            {
                **OWNED,
                "id": JOINT,
                "name": "Joint investing",
                "type": "non_registered",
                "owner_id": ALEX,
                "owner_pct": 50,
                "co_owner_id": SAM,
                "co_owner_pct": 50,
            },
        ),
        (
            "account_value",
            {
                **AS_OF,
                "account_id": JOINT,
                "balance": Decimal("20000.00"),
                "acb": Decimal("15000.00"),
            },
        ),
        (
            "cash_flow",
            {
                **OWNED,
                **TODAY,
                **CPI,
                "id": PAY,
                "person_id": ALEX,
                "name": "Alex salary",
                "direction": "income",
                "category": "employment",
                "annual_amount": Decimal("60000.00"),
                "start_age": 45,
                "end_age": 65,
            },
        ),
        (
            "property",
            {
                **OWNED,
                "id": CONDO,
                "name": "Sample condo",
                "use": "rental",
                "owner_id": ALEX,
                "owner_pct": 40,
                "co_owner_id": SAM,
                "co_owner_pct": 40,
                "outside_pct": 20,
                "sale_date": date(2040, 6, 30),
            },
        ),
        (
            "property_value",
            {
                **AS_OF,
                "property_id": CONDO,
                "market_value": Decimal("300000.00"),
                "land_acb": Decimal("50000.00"),
                "building_acb": Decimal("200000.00"),
                "owner_ucc": Decimal("70000.00"),
                "co_owner_ucc": Decimal("80000.00"),
            },
        ),
        (
            "rental_line",
            {
                **OWNED,
                "property_id": CONDO,
                "year": 2026,
                "category": "rent",
                "recurring": True,
                "amount": Decimal("18000.00"),
            },
        ),
        (
            "debt",
            {
                **OWNED,
                "id": MORTGAGE,
                "property_id": CONDO,
                "name": "Condo mortgage",
                "type": "mortgage",
                "rate_pct": Decimal("4.2500"),
                "compounding": "semi_annual",
                "payment": Decimal("900.00"),
                "payment_frequency": "monthly",
                "renewal_date": date(2029, 5, 1),
            },
        ),
        (
            "debt_value",
            {**AS_OF, "debt_id": MORTGAGE, "balance": Decimal("150000.00")},
        ),
        (
            "pension",
            {
                **OWNED,
                **TODAY,
                "id": DB_PLAN,
                "person_id": SAM,
                "name": "Sample DB plan",
                "start_date": date(2042, 10, 1),
                "annual_before_65": Decimal("20000.00"),
                "annual_from_65": Decimal("14000.00"),
                "inflation_pct": 60,
                "extra_growth_pct": 0,
                "survivor_pct": 60,
            },
        ),
    ],
}

INTENDED_CHANGES = {
    ("004_link_requester", "auth_session"): (
        "Older sessions don't record how they signed in, so people sign in again."
    ),
}


def revisions() -> list[str]:
    scripts = ScriptDirectory.from_config(Config(ALEMBIC))
    return [revision.revision for revision in scripts.walk_revisions()][::-1]


@pytest.fixture
def database(monkeypatch: pytest.MonkeyPatch) -> Iterator[psycopg.Connection[Row]]:
    base = os.getenv("TEST_DATABASE_URL")
    if not base:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL migration tests")
    schema = f"migration_test_{uuid4().hex}"
    parsed = urlsplit(base)
    query = parse_qs(parsed.query)
    query["options"] = [f"-csearch_path={schema}"]
    url = urlunsplit(parsed._replace(query=urlencode(query, doseq=True)))
    monkeypatch.delenv("DATABASE_URL_FILE", raising=False)
    monkeypatch.setenv("DATABASE_URL", url)
    name = sql.Identifier(schema)
    with psycopg.connect(base, autocommit=True) as owner:
        owner.execute(sql.SQL("CREATE SCHEMA {}").format(name))
        try:
            with psycopg.connect(
                url, autocommit=True, row_factory=dict_row, prepare_threshold=None
            ) as opened:
                yield opened
        finally:
            owner.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(name))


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
