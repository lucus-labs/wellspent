"""Check the rules the database enforces on the household's facts."""

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from app.modules.migrations.tests.test_migration_data import (
    ALEMBIC,
    ALEX,
    CONDO,
    HOUSEHOLD,
    JOINT,
    MORTGAGE,
    PAY,
    RRSP,
    SAM,
    SAMPLES,
    Row,
    contents,
    insert,
)
from psycopg import errors, sql

Database = psycopg.Connection[Row]

FACTS = SAMPLES["005_household_facts"]
TABLES = sorted({table for table, _ in FACTS})
OTHER_HOUSEHOLD = UUID("00000000-0000-4000-8000-000000000009")


@pytest.fixture
def facts(database: Database) -> Database:
    """A household holding the sample facts and no user accounts."""
    command.upgrade(Config(ALEMBIC), "head")
    insert(database, "household", {"id": HOUSEHOLD, "name": "Sample household"})
    for table, row in FACTS:
        insert(database, table, row)
    return database


def sample(table: str, **values: Any) -> Row:
    """Return the first sample row for the table that has these values."""
    return next(
        dict(row)
        for name, row in FACTS
        if name == table and values.items() <= row.items()
    )


def set_all(database: Database, table: str, column: str, value: Any) -> None:
    """Change a column in every row that already has a value for it."""
    changed = database.execute(
        sql.SQL("UPDATE {table} SET {column} = %s WHERE {column} IS NOT NULL").format(
            table=sql.Identifier(table), column=sql.Identifier(column)
        ),
        [value],
    )
    assert changed.rowcount, f"no sample has a value for {table}.{column}"


def delete(database: Database, table: str, id: UUID) -> None:
    deleted = database.execute(
        sql.SQL("DELETE FROM {} WHERE id = %s").format(sql.Identifier(table)), [id]
    )
    assert deleted.rowcount == 1


def counts(database: Database) -> dict[str, int]:
    return {table: len(rows) for table, rows in contents(database).items()}


def numeric_columns(database: Database) -> list[tuple[str, str, tuple[int, int]]]:
    rows = database.execute(
        """SELECT table_name, column_name, numeric_precision, numeric_scale
           FROM information_schema.columns
           WHERE table_schema = current_schema() AND data_type = 'numeric'
             AND table_name = ANY(%s)""",
        [TABLES],
    ).fetchall()
    return [
        (
            row["table_name"],
            row["column_name"],
            (row["numeric_precision"], row["numeric_scale"]),
        )
        for row in rows
    ]


def links(database: Database) -> list[Row]:
    """Return every link from a fact to another fact."""
    return database.execute(
        """SELECT c.conname AS name, c.conrelid::regclass::text AS source,
                  c.confrelid::regclass::text AS target, a.attname AS column
           FROM pg_constraint c
           JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = ANY(c.conkey)
           WHERE c.contype = 'f' AND c.connamespace = current_schema()::regnamespace
             AND c.conrelid::regclass::text = ANY(%s)
             AND c.confrelid <> 'household'::regclass AND a.attname <> 'household_id'
           ORDER BY name""",
        [TABLES],
    ).fetchall()


def broken_rule(error: pytest.ExceptionInfo[psycopg.Error]) -> str | None:
    return error.value.diag.constraint_name


def test_household_gets_a_province_and_base_year(facts: Database) -> None:
    [household] = contents(facts)["household"]
    assert household["province"] == "AB"
    assert household["base_year"] == datetime.now(ZoneInfo("America/Edmonton")).year
    with pytest.raises(errors.CheckViolation):
        facts.execute("UPDATE household SET province = 'BC'")


def test_only_dependants_can_share_a_role(facts: Database) -> None:
    for role in ("primary", "spouse"):
        with pytest.raises(errors.UniqueViolation):
            insert(facts, "person", {**sample("person", role=role), "id": uuid4()})
    for _ in range(2):
        child = {**sample("person"), "id": uuid4(), "role": "dependant"}
        insert(facts, "person", child)


@pytest.mark.parametrize("table", ["account", "property"])
@pytest.mark.parametrize(
    ("shares", "rule"),
    [
        ({"owner_pct": 45, "co_owner_pct": 45, "outside_pct": 0}, "owned_in_full"),
        ({"owner_pct": 55, "co_owner_pct": 55, "outside_pct": 0}, "owned_in_full"),
        ({"co_owner_id": ALEX}, "owners"),
        ({"owner_pct": 100, "co_owner_pct": 0, "outside_pct": 0}, "owners"),
        ({"co_owner_id": None}, "owners"),
        ({"owner_pct": 0, "co_owner_pct": 50, "outside_pct": 50}, "owners"),
    ],
    ids=[
        "total of 90",
        "total of 110",
        "same person twice",
        "co-owner with 0%",
        "share without a co-owner",
        "owner with 0%",
    ],
)
def test_bad_ownership_is_rejected(
    facts: Database, table: str, shares: Row, rule: str
) -> None:
    row = {**sample(table, co_owner_id=SAM), "id": uuid4(), **shares}
    with pytest.raises(errors.CheckViolation) as error:
        insert(facts, table, row)
    assert broken_rule(error) == f"ck_{table}_{rule}"


@pytest.mark.parametrize(
    "shares",
    [
        {"owner_pct": 50, "co_owner_id": SAM, "co_owner_pct": 50},
        {"owner_pct": 50, "outside_pct": 50},
    ],
    ids=["joint", "part owned outside the household"],
)
def test_registered_account_has_one_owner(facts: Database, shares: Row) -> None:
    with pytest.raises(errors.CheckViolation) as error:
        insert(
            facts, "account", {**sample("account", id=RRSP), "id": uuid4(), **shares}
        )
    assert broken_rule(error) == "ck_account_registered_owner"


def test_no_column_is_a_float(facts: Database) -> None:
    floats = facts.execute(
        """SELECT table_name, column_name FROM information_schema.columns
           WHERE table_schema = current_schema()
             AND data_type IN ('real', 'double precision')"""
    ).fetchall()
    assert floats == []
    money, percentage = (14, 2), (7, 4)
    for table, column, size in numeric_columns(facts):
        expected = percentage if column.endswith("_pct") else money
        assert size == expected, f"{table}.{column}"


def test_impossible_amounts_are_rejected(facts: Database) -> None:
    columns = numeric_columns(facts)
    assert columns
    for table, column, _ in columns:
        if column.endswith("_pct"):
            bad = ["NaN", "-20.0001", "100.0001"]
        elif column == "room":
            bad = ["NaN"]
        else:
            bad = ["NaN", "-0.01"]
        for value in bad:
            with pytest.raises(errors.CheckViolation):
                set_all(facts, table, column, value)
                pytest.fail(f"{table}.{column} accepted {value}")
    # An over-contribution leaves less than no room.
    set_all(facts, "contribution_room", "room", "-500.00")


@pytest.mark.parametrize("table", ["cash_flow", "pension"])
def test_projected_amounts_need_their_dollars_and_year(
    facts: Database, table: str
) -> None:
    row = sample(table)
    cases: list[tuple[Row, type[psycopg.Error]]] = [
        ({"dollars": None}, errors.NotNullViolation),
        ({"dollars_year": None}, errors.CheckViolation),
        ({"dollars": "future"}, errors.CheckViolation),
        ({"dollars_year": 26}, errors.CheckViolation),
    ]
    for change, expected in cases:
        with pytest.raises(expected):
            insert(facts, table, {**row, "id": uuid4(), **change})
    future = {"id": uuid4(), "dollars": "future", "dollars_year": None}
    insert(facts, table, {**row, **future})


def test_cash_flow_ages_can_be_blank_but_not_reversed(facts: Database) -> None:
    row = sample("cash_flow", id=PAY)
    bad: list[Row] = [
        {"start_age": 65, "end_age": 65},
        {"start_age": None, "end_age": 121},
    ]
    blank: list[Row] = [{"start_age": None}, {"end_age": None}]
    for ages in bad:
        with pytest.raises(errors.CheckViolation) as error:
            insert(facts, "cash_flow", {**row, "id": uuid4(), **ages})
        assert broken_rule(error) == "ck_cash_flow_ages"
    for ages in blank:
        insert(facts, "cash_flow", {**row, "id": uuid4(), **ages})


def test_only_expenses_can_be_shared(facts: Database) -> None:
    row = {**sample("cash_flow", id=PAY), "shared": True}
    with pytest.raises(errors.CheckViolation) as error:
        insert(facts, "cash_flow", {**row, "id": uuid4()})
    assert broken_rule(error) == "ck_cash_flow_category"
    expense = {"id": uuid4(), "direction": "expense", "category": "living"}
    insert(facts, "cash_flow", {**row, **expense})


def test_rental_lines_hold_one_regular_and_one_one_time_amount_a_year(
    facts: Database,
) -> None:
    line = sample("rental_line")
    one_time = {**line, "recurring": False}
    insert(facts, "rental_line", one_time)
    for repeat in (line, one_time):
        with pytest.raises(errors.UniqueViolation):
            insert(facts, "rental_line", {**repeat, "amount": 1})
    insert(facts, "rental_line", {**line, "year": 2027})
    with pytest.raises(errors.CheckViolation) as error:
        insert(facts, "rental_line", {**line, "category": "mortgage_interest"})
    assert broken_rule(error) == "ck_rental_line_category"


def test_every_fact_belongs_to_a_household(facts: Database) -> None:
    for table in TABLES:
        with pytest.raises(errors.NotNullViolation) as error:
            set_all(facts, table, "household_id", None)
        assert error.value.diag.column_name == "household_id"


def test_links_to_another_household_are_rejected(facts: Database) -> None:
    facts.execute(
        """ALTER TABLE household DROP CONSTRAINT ck_household_singleton,
                                 DROP CONSTRAINT uq_household_singleton"""
    )
    insert(facts, "household", {"id": OTHER_HOUSEHOLD, "name": "Other household"})
    theirs = {
        table: {**sample(table), "id": uuid4(), "household_id": OTHER_HOUSEHOLD}
        for table in ("person", "account", "property", "debt")
    }
    owner = {"owner_id": theirs["person"]["id"]}
    theirs["account"] |= owner
    theirs["property"] |= {
        **owner,
        "owner_pct": 100,
        "co_owner_id": None,
        "co_owner_pct": 0,
        "outside_pct": 0,
    }
    theirs["debt"] |= {"property_id": theirs["property"]["id"]}
    for table, row in theirs.items():
        insert(facts, table, row)

    found = links(facts)
    assert {link["target"] for link in found} == set(theirs)
    for link in found:
        with pytest.raises(errors.ForeignKeyViolation) as error:
            facts.execute(
                sql.SQL(
                    "UPDATE {} SET {} = %s WHERE household_id = %s AND {} IS NOT NULL"
                ).format(
                    sql.Identifier(link["source"]),
                    sql.Identifier(link["column"]),
                    sql.Identifier(link["column"]),
                ),
                [theirs[link["target"]]["id"], HOUSEHOLD],
            )
            pytest.fail(f"{link['name']} accepted another household's record")
        assert broken_rule(error) == link["name"]


def test_deleting_a_record_deletes_its_own_values(facts: Database) -> None:
    child = uuid4()
    insert(facts, "person", {**sample("person"), "id": child, "role": "dependant"})
    for table in ("cpp_earnings", "contribution_room"):
        insert(facts, table, {**sample(table), "person_id": child})

    for table, id, values in [
        ("person", child, ["cpp_earnings", "contribution_room"]),
        ("account", JOINT, ["account_value"]),
        ("debt", MORTGAGE, ["debt_value"]),
        ("property", CONDO, ["property_value", "rental_line"]),
    ]:
        before = counts(facts)
        delete(facts, table, id)
        removed = {name: before[name] - left for name, left in counts(facts).items()}
        assert {name for name, count in removed.items() if count} == {table, *values}
        assert set(removed.values()) == {0, 1}


@pytest.mark.parametrize(
    ("table", "column"),
    [
        ("account", "owner_id"),
        ("account", "co_owner_id"),
        ("property", "owner_id"),
        ("property", "co_owner_id"),
        ("cash_flow", "person_id"),
        ("pension", "person_id"),
    ],
)
def test_person_with_records_cannot_be_deleted(
    facts: Database, table: str, column: str
) -> None:
    person = uuid4()
    insert(facts, "person", {**sample("person"), "id": person, "role": "dependant"})
    set_all(facts, table, column, person)
    with pytest.raises(errors.ForeignKeyViolation) as error:
        delete(facts, "person", person)
    assert broken_rule(error) == f"fk_{table}_{column}"


def test_property_with_a_debt_cannot_be_deleted(facts: Database) -> None:
    with pytest.raises(errors.ForeignKeyViolation) as error:
        delete(facts, "property", CONDO)
    assert broken_rule(error) == "fk_debt_property_id"


def test_household_with_records_cannot_be_deleted(facts: Database) -> None:
    refusing = facts.execute(
        """SELECT conrelid::regclass::text AS name FROM pg_constraint
           WHERE contype = 'f' AND confrelid = 'household'::regclass
             AND confdeltype = 'a' AND conrelid::regclass::text = ANY(%s)""",
        [TABLES],
    ).fetchall()
    assert sorted(row["name"] for row in refusing) == TABLES

    with pytest.raises(errors.ForeignKeyViolation):
        delete(facts, "household", HOUSEHOLD)
    for table in ("debt", "property", "account", "cash_flow", "pension"):
        facts.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(table)))
    with pytest.raises(errors.ForeignKeyViolation) as error:
        delete(facts, "household", HOUSEHOLD)
    assert broken_rule(error) in {
        f"{table}_household_id_fkey"
        for table in ("person", "cpp_earnings", "contribution_room")
    }
    facts.execute("DELETE FROM person")
    delete(facts, "household", HOUSEHOLD)
