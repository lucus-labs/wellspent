"""Save each adult's pay by year.

Revision ID: 008_adult_pay
Revises: 007_second_adult
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "008_adult_pay"
down_revision = "007_second_adult"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_unique_constraint(
        "second_adult_household_id_id_key", "second_adult", ["household_id", "id"]
    )
    # The API checks salary and schedule details. Row checks can put them in database logs.
    op.create_table(
        "adult_pay",
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            nullable=False,
        ),
        sa.Column("second_adult_id", postgresql.UUID(as_uuid=True)),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("salary", sa.Numeric()),
        sa.Column("schedule", sa.Text()),
        sa.Column("payday", sa.Date()),
        sa.Column("first_day", sa.SmallInteger()),
        sa.Column("second_day", sa.SmallInteger()),
        sa.UniqueConstraint(
            "household_id",
            "year",
            "second_adult_id",
            postgresql_nulls_not_distinct=True,
        ),
        sa.ForeignKeyConstraint(
            ["household_id", "second_adult_id"],
            ["second_adult.household_id", "second_adult.id"],
        ),
    )


def downgrade() -> None:
    op.drop_table("adult_pay")
    op.drop_constraint(
        "second_adult_household_id_id_key", "second_adult", type_="unique"
    )
