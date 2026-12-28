"""Create the household's facts: people, accounts, cash flows, debts and properties.

Revision ID: 005_household_facts
Revises: 004_link_requester
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "005_household_facts"
down_revision = "004_link_requester"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)


def key() -> sa.Column:
    return sa.Column("id", UUID, primary_key=True)


def household() -> sa.Column:
    return sa.Column(
        "household_id", UUID, sa.ForeignKey("household.id"), nullable=False
    )


def referable(table: str) -> sa.UniqueConstraint:
    """Let other tables point here together with the household."""
    return sa.UniqueConstraint("household_id", "id", name=f"uq_{table}_household_id")


def belongs_to(
    table: str, column: str, target: str, ondelete: str | None = None
) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["household_id", column],
        [f"{target}.household_id", f"{target}.id"],
        name=f"fk_{table}_{column}",
        ondelete=ondelete,
    )


def one_of(table: str, column: str, *values: str) -> sa.CheckConstraint:
    allowed = ", ".join(f"'{value}'" for value in values)
    return sa.CheckConstraint(f"{column} IN ({allowed})", name=f"ck_{table}_{column}")


def money(name: str, nullable: bool = False) -> sa.Column:
    # NaN counts as larger than any number, so ">= 0" alone would let it in.
    return sa.Column(
        name,
        sa.Numeric(14, 2),
        sa.CheckConstraint(f"{name} >= 0 AND {name} <> 'NaN'"),
        nullable=nullable,
    )


def percent(
    name: str, low: int = 0, high: int = 100, default: str | None = None
) -> sa.Column:
    return sa.Column(
        name,
        sa.Numeric(7, 4),
        sa.CheckConstraint(f"{name} BETWEEN {low} AND {high}"),
        nullable=False,
        server_default=default,
    )


def dollars(table: str) -> list[sa.Column | sa.CheckConstraint]:
    return [
        sa.Column("dollars", sa.Text(), nullable=False),
        sa.Column("dollars_year", sa.SmallInteger()),
        one_of(table, "dollars", "today", "future"),
        sa.CheckConstraint(
            "(dollars = 'today') = (dollars_year IS NOT NULL) "
            "AND dollars_year BETWEEN 2000 AND 2100",
            name=f"ck_{table}_dollars_year",
        ),
    ]


def growth() -> list[sa.Column]:
    return [percent("inflation_pct", 0, 100), percent("extra_growth_pct", -20, 20)]


def owners(table: str) -> list[sa.Column | sa.Constraint]:
    return [
        sa.Column("owner_id", UUID, nullable=False),
        sa.Column("co_owner_id", UUID),
        percent("owner_pct", default="100"),
        percent("co_owner_pct", default="0"),
        percent("outside_pct", default="0"),
        belongs_to(table, "owner_id", "person"),
        belongs_to(table, "co_owner_id", "person"),
        sa.CheckConstraint(
            "owner_pct + co_owner_pct + outside_pct = 100",
            name=f"ck_{table}_owned_in_full",
        ),
        sa.CheckConstraint(
            "owner_pct > 0 AND co_owner_id IS DISTINCT FROM owner_id "
            "AND (co_owner_id IS NOT NULL) = (co_owner_pct > 0)",
            name=f"ck_{table}_owners",
        ),
    ]


def index(table: str, *columns: str) -> None:
    for column in columns:
        op.create_index(f"ix_{table}_{column}", table, ["household_id", column])


def upgrade() -> None:
    op.add_column(
        "household",
        sa.Column("province", sa.Text(), nullable=False, server_default="AB"),
    )
    op.create_check_constraint("ck_household_province", "household", "province = 'AB'")
    op.add_column(
        "household",
        sa.Column(
            "base_year",
            sa.SmallInteger(),
            nullable=False,
            server_default=sa.text(
                "EXTRACT(YEAR FROM now() AT TIME ZONE 'America/Edmonton')"
            ),
        ),
    )
    op.create_check_constraint(
        "ck_household_base_year", "household", "base_year BETWEEN 2026 AND 2100"
    )

    op.create_table(
        "person",
        key(),
        household(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("birth_date", sa.Date(), nullable=False),
        sa.Column("residence_years", sa.SmallInteger()),
        sa.Column("residence_as_of", sa.Date()),
        referable("person"),
        one_of("person", "role", "primary", "spouse", "dependant"),
        sa.CheckConstraint(
            "(residence_years IS NULL) = (residence_as_of IS NULL) "
            "AND residence_years BETWEEN 0 AND 100",
            name="ck_person_residence",
        ),
    )
    op.create_index(
        "uq_person_role",
        "person",
        ["household_id", "role"],
        unique=True,
        postgresql_where=sa.text("role <> 'dependant'"),
    )
    op.create_table(
        "cpp_earnings",
        household(),
        sa.Column("person_id", UUID, primary_key=True),
        sa.Column("year", sa.SmallInteger(), primary_key=True, autoincrement=False),
        money("pensionable_earnings"),
        belongs_to("cpp_earnings", "person_id", "person", "CASCADE"),
        sa.CheckConstraint("year BETWEEN 1966 AND 2100", name="ck_cpp_earnings_year"),
    )
    op.create_table(
        "contribution_room",
        household(),
        sa.Column("person_id", UUID, primary_key=True),
        sa.Column("plan", sa.Text(), primary_key=True),
        sa.Column("as_of", sa.Date(), primary_key=True),
        sa.Column(
            "room",
            sa.Numeric(14, 2),
            sa.CheckConstraint("room <> 'NaN'"),
            nullable=False,
        ),
        belongs_to("contribution_room", "person_id", "person", "CASCADE"),
        one_of("contribution_room", "plan", "rrsp", "tfsa", "fhsa"),
    )

    op.create_table(
        "account",
        key(),
        household(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        *owners("account"),
        one_of(
            "account",
            "type",
            *("cash", "non_registered", "rrsp", "spousal_rrsp", "group_rrsp"),
            *("rrif", "spousal_rrif", "tfsa", "fhsa", "lira", "lif", "dcpp", "dpsp"),
        ),
        sa.CheckConstraint(
            "type IN ('cash', 'non_registered') OR owner_pct = 100",
            name="ck_account_registered_owner",
        ),
        referable("account"),
    )
    index("account", "owner_id", "co_owner_id")
    op.create_table(
        "account_value",
        household(),
        sa.Column("account_id", UUID, primary_key=True),
        sa.Column("as_of", sa.Date(), primary_key=True),
        money("balance"),
        money("acb", nullable=True),
        belongs_to("account_value", "account_id", "account", "CASCADE"),
    )

    op.create_table(
        "cash_flow",
        key(),
        household(),
        sa.Column("person_id", UUID, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("direction", sa.Text(), nullable=False),
        sa.Column("category", sa.Text(), nullable=False),
        sa.Column("shared", sa.Boolean(), nullable=False, server_default=sa.false()),
        money("annual_amount"),
        *dollars("cash_flow"),
        sa.Column("start_age", sa.SmallInteger()),
        sa.Column("end_age", sa.SmallInteger()),
        *growth(),
        belongs_to("cash_flow", "person_id", "person"),
        referable("cash_flow"),
        sa.CheckConstraint(
            "(direction = 'income' AND NOT shared AND category IN "
            "('employment', 'self_employment', 'other_taxable', 'not_taxable')) "
            "OR (direction = 'expense' AND category IN "
            "('living', 'housing', 'medical', 'child_care', 'donation', 'other'))",
            name="ck_cash_flow_category",
        ),
        sa.CheckConstraint(
            "start_age BETWEEN 0 AND 120 AND end_age BETWEEN 0 AND 120 "
            "AND start_age < end_age",
            name="ck_cash_flow_ages",
        ),
    )
    index("cash_flow", "person_id")

    op.create_table(
        "property",
        key(),
        household(),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("use", sa.Text(), nullable=False),
        *owners("property"),
        sa.Column("sale_date", sa.Date()),
        one_of("property", "use", "home", "rental"),
        referable("property"),
    )
    index("property", "owner_id", "co_owner_id")
    op.create_table(
        "property_value",
        household(),
        sa.Column("property_id", UUID, primary_key=True),
        sa.Column("as_of", sa.Date(), primary_key=True),
        money("market_value"),
        money("land_acb"),
        money("building_acb"),
        money("owner_ucc", nullable=True),
        money("co_owner_ucc", nullable=True),
        belongs_to("property_value", "property_id", "property", "CASCADE"),
    )
    op.create_table(
        "rental_line",
        household(),
        sa.Column("property_id", UUID, primary_key=True),
        sa.Column("year", sa.SmallInteger(), primary_key=True, autoincrement=False),
        sa.Column("category", sa.Text(), primary_key=True),
        # A year's regular and one-time amounts add up; only the regular one carries on.
        sa.Column("recurring", sa.Boolean(), primary_key=True),
        money("amount"),
        belongs_to("rental_line", "property_id", "property", "CASCADE"),
        sa.CheckConstraint("year BETWEEN 2000 AND 2100", name="ck_rental_line_year"),
        one_of(
            "rental_line",
            "category",
            *("rent", "other_income", "advertising", "insurance", "office"),
            *("professional_fees", "management", "repairs", "wages", "property_tax"),
            *("travel", "utilities", "motor_vehicle", "other_expense"),
        ),
    )

    op.create_table(
        "debt",
        key(),
        household(),
        sa.Column("property_id", UUID),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        percent("rate_pct"),
        sa.Column("compounding", sa.Text(), nullable=False),
        money("payment"),
        sa.Column("payment_frequency", sa.Text(), nullable=False),
        sa.Column("renewal_date", sa.Date()),
        belongs_to("debt", "property_id", "property"),
        referable("debt"),
        one_of("debt", "type", "mortgage", "line_of_credit", "loan", "credit_card"),
        one_of("debt", "compounding", "monthly", "semi_annual"),
        one_of(
            "debt",
            "payment_frequency",
            *("weekly", "biweekly", "semi_monthly", "monthly"),
        ),
    )
    index("debt", "property_id")
    op.create_table(
        "debt_value",
        household(),
        sa.Column("debt_id", UUID, primary_key=True),
        sa.Column("as_of", sa.Date(), primary_key=True),
        money("balance"),
        belongs_to("debt_value", "debt_id", "debt", "CASCADE"),
    )

    op.create_table(
        "pension",
        key(),
        household(),
        sa.Column("person_id", UUID, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        money("annual_before_65"),
        money("annual_from_65"),
        *dollars("pension"),
        *growth(),
        percent("survivor_pct"),
        belongs_to("pension", "person_id", "person"),
        referable("pension"),
    )
    index("pension", "person_id")


def downgrade() -> None:
    for table in (
        *("pension", "debt_value", "debt", "rental_line", "property_value"),
        *("property", "cash_flow", "account_value", "account"),
        *("contribution_room", "cpp_earnings", "person"),
    ):
        op.drop_table(table)
    op.drop_column("household", "base_year")
    op.drop_column("household", "province")
