"""LuxForge sign-in: which Foundry account is which Securo user

One row per linked account, unique both ways, removed with its user. Never
alters a Securo table.

Revision ID: lf_0001
Revises:
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "lf_0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

requires_securo: str = "135"


def upgrade() -> None:
    op.create_table(
        "lf_account_links",
        sa.Column("account_id", sa.String(36), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("linked_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("origin", sa.String(16), nullable=False),
        sa.UniqueConstraint("user_id", name="uq_lf_account_links_user_id"),
        sa.CheckConstraint("origin IN ('first_use', 'moved')", name="ck_lf_account_links_origin"),
    )


def downgrade() -> None:
    op.drop_table("lf_account_links")
