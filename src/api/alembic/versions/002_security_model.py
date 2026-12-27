"""Create the phase-0 household and authentication tables.

Revision ID: 002_security_model
Revises: 001_initial
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "002_security_model"
down_revision = "001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "household",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("singleton", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("singleton", name="ck_household_singleton"),
        sa.UniqueConstraint("singleton", name="uq_household_singleton"),
    )
    op.create_table(
        "app_user",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("username", sa.Text(), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text()),
        sa.Column("email", sa.Text()),
        sa.Column(
            "email_verified", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
        sa.Column("is_admin", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "household_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("household.id"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "uq_app_user_verified_email",
        "app_user",
        [sa.text("lower(email)")],
        unique=True,
        postgresql_where=sa.text("email_verified AND email IS NOT NULL"),
    )
    op.create_table(
        "oidc_identity",
        sa.Column("issuer", sa.Text(), primary_key=True),
        sa.Column("subject", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id"),
            nullable=False,
        ),
    )
    op.create_table(
        "auth_session",
        sa.Column("id_hash", sa.Text(), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("app_user.id"),
            nullable=False,
        ),
        sa.Column("csrf_token", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("absolute_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "created_at < absolute_expires_at", name="ck_auth_session_expiry"
        ),
        sa.CheckConstraint(
            "last_seen_at >= created_at AND last_seen_at <= absolute_expires_at",
            name="ck_auth_session_last_seen",
        ),
    )
    op.create_index(
        "ix_auth_session_absolute_expires_at", "auth_session", ["absolute_expires_at"]
    )
    op.create_table(
        "auth_transaction",
        sa.Column("id_hash", sa.Text(), primary_key=True),
        sa.Column("state", sa.Text(), nullable=False, unique=True),
        sa.Column("nonce", sa.Text(), nullable=False),
        sa.Column("code_verifier", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "created_at < expires_at", name="ck_auth_transaction_expiry"
        ),
    )
    op.create_index(
        "ix_auth_transaction_expires_at", "auth_transaction", ["expires_at"]
    )
    op.create_table(
        "oidc_link_request",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("issuer", sa.Text(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint(
            "created_at < expires_at", name="ck_oidc_link_request_expiry"
        ),
    )
    op.create_index(
        "ix_oidc_link_request_expires_at", "oidc_link_request", ["expires_at"]
    )
    op.create_table(
        "auth_rate_limit",
        sa.Column("bucket", sa.Text(), primary_key=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempts >= 0", name="ck_auth_rate_limit_attempts"),
    )
    op.create_table(
        "auth_bootstrap",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("id = 1", name="ck_auth_bootstrap_singleton"),
    )


def downgrade() -> None:
    op.drop_table("auth_bootstrap")
    op.drop_table("auth_rate_limit")
    op.drop_index("ix_oidc_link_request_expires_at", table_name="oidc_link_request")
    op.drop_table("oidc_link_request")
    op.drop_index("ix_auth_transaction_expires_at", table_name="auth_transaction")
    op.drop_table("auth_transaction")
    op.drop_index("ix_auth_session_absolute_expires_at", table_name="auth_session")
    op.drop_table("auth_session")
    op.drop_table("oidc_identity")
    op.drop_index("uq_app_user_verified_email", table_name="app_user")
    op.drop_table("app_user")
    op.drop_table("household")
