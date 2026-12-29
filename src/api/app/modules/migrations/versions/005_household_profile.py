"""Save one adult's name and birth date for each household.

Revision ID: 005_household_profile
Revises: 004_link_requester
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "005_household_profile"
down_revision = "004_link_requester"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Don't add a CHECK, NOT NULL or length rule to name or birth_date. If one is
    # broken, PostgreSQL can write the whole row to its log. The API checks them.
    op.create_table(
        "household_profile",
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            primary_key=True,
        ),
        sa.Column("name", sa.Text()),
        sa.Column("birth_date", sa.Date()),
    )


def downgrade() -> None:
    op.drop_table("household_profile")
