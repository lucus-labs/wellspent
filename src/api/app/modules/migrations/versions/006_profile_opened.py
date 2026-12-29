"""Remember which accounts the profile has already opened by itself for.

Revision ID: 006_profile_opened
Revises: 005_household_profile
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "006_profile_opened"
down_revision = "005_household_profile"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profile_opened",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id"),
            primary_key=True,
        ),
    )


def downgrade() -> None:
    op.drop_table("profile_opened")
