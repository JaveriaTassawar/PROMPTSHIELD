"""add users.last_seen_at

A plain ADD COLUMN, not batch mode: see 7c1f0a9be2d4 for why rebuilding
`users` on SQLite would delete learning progress and simulation sessions.

Revision ID: a4d2e81c7b35
Revises: 7c1f0a9be2d4
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a4d2e81c7b35"
down_revision: Union[str, Sequence[str], None] = "7c1f0a9be2d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_users_last_seen_at", "users", ["last_seen_at"])


def downgrade() -> None:
    op.drop_index("ix_users_last_seen_at", table_name="users")
    op.drop_column("users", "last_seen_at")
