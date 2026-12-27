"""Record who requested an identity link and how each session signed in.

Revision ID: 004_link_requester
Revises: 003_session_authentication_time
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "004_link_requester"
down_revision = "003_session_authentication_time"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("auth_transaction", "oidc_link_request"):
        op.add_column(
            table,
            sa.Column(
                "requester_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("app_user.id"),
            ),
        )
    op.add_column("oidc_link_request", sa.Column("claimed_name", sa.Text()))
    op.add_column("oidc_link_request", sa.Column("claimed_email", sa.Text()))
    # Existing sessions do not record a sign-in method, so they must sign in again.
    op.execute("DELETE FROM auth_session")
    op.add_column("auth_session", sa.Column("auth_method", sa.Text(), nullable=False))
    op.create_check_constraint(
        "ck_auth_session_method", "auth_session", "auth_method IN ('local', 'oidc')"
    )
    op.create_index(
        "ix_auth_rate_limit_window_start", "auth_rate_limit", ["window_start"]
    )


def downgrade() -> None:
    op.drop_index("ix_auth_rate_limit_window_start", table_name="auth_rate_limit")
    op.drop_constraint("ck_auth_session_method", "auth_session", type_="check")
    op.drop_column("auth_session", "auth_method")
    op.drop_column("oidc_link_request", "claimed_email")
    op.drop_column("oidc_link_request", "claimed_name")
    for table in ("oidc_link_request", "auth_transaction"):
        op.drop_column(table, "requester_id")
