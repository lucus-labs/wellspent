"""Track the time of the authentication underlying each session.

Revision ID: 003_session_authentication_time
Revises: 002_security_model
"""

import sqlalchemy as sa
from alembic import op

revision = "003_session_authentication_time"
down_revision = "002_security_model"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "auth_session",
        sa.Column("authenticated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE auth_session SET authenticated_at = created_at")
    op.alter_column("auth_session", "authenticated_at", nullable=False)


def downgrade() -> None:
    op.drop_column("auth_session", "authenticated_at")
