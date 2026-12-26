"""Create the initial migration marker table.

Revision ID: 001_initial
Revises:
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if not inspect(bind).has_table("schema_migrations"):
        op.create_table(
            "schema_migrations",
            sa.Column("version", sa.Text(), nullable=False),
            sa.Column(
                "applied_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            ),
            sa.PrimaryKeyConstraint("version"),
        )


def downgrade() -> None:
    op.drop_table("schema_migrations")
