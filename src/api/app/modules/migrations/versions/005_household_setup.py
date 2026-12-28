"""Save what a household enters during setup, and how far it has got.

Revision ID: 005_household_setup
Revises: 004_link_requester
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "005_household_setup"
down_revision = "004_link_requester"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A household with no row hasn't got past the first step. One that skipped the
    # first step has a row with no name or birth date.
    op.create_table(
        "household_setup",
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            primary_key=True,
        ),
        sa.Column("step", sa.Text(), nullable=False),
        sa.Column("name", sa.Text()),
        sa.Column("birth_date", sa.Date()),
        sa.CheckConstraint(
            "step IN ('summary', 'done')", name="ck_household_setup_step"
        ),
    )


def downgrade() -> None:
    op.drop_table("household_setup")
