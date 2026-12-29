"""Save a second adult's name and birth date for each household.

Revision ID: 007_second_adult
Revises: 006_profile_opened
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "007_second_adult"
down_revision = "006_profile_opened"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The first adult stays in household_profile. The primary key allows only one more.
    # Don't add a CHECK, NOT NULL or length rule to id, name or birth_date. If one is
    # broken, PostgreSQL can write the whole row to its log. The API checks them.
    op.create_table(
        "second_adult",
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            primary_key=True,
        ),
        sa.Column("id", postgresql.UUID(as_uuid=True)),
        sa.Column("name", sa.Text()),
        sa.Column("birth_date", sa.Date()),
    )


def downgrade() -> None:
    op.drop_table("second_adult")
