"""Save a household's spending categories and monthly totals.

Revision ID: 009_spending
Revises: 008_adult_pay
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "009_spending"
down_revision = "008_adult_pay"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Only keys, references and key NOT NULLs. The API checks every typed value, because a
    # row that breaks a table rule can be written to the database log.
    op.create_table(
        "spending_setup",
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            primary_key=True,
        ),
    )
    op.create_table(
        "spending_category",
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            nullable=False,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.Text()),
        sa.PrimaryKeyConstraint("household_id", "id"),
    )
    op.create_table(
        "spending_total",
        sa.Column("household_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("category_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric()),
        sa.Column("description", sa.Text()),
        sa.PrimaryKeyConstraint("household_id", "category_id", "month"),
        sa.ForeignKeyConstraint(
            ["household_id", "category_id"],
            ["spending_category.household_id", "spending_category.id"],
        ),
    )


def downgrade() -> None:
    op.drop_table("spending_total")
    op.drop_table("spending_category")
    op.drop_table("spending_setup")
