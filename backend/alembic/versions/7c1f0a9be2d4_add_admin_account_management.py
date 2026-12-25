"""add admin account management

Adds users.session_stamp, audit_logs and password_reset_tokens.

WHY users IS NOT ALTERED IN BATCH MODE
--------------------------------------
Batch mode rebuilds the table: copy the rows, DROP the old one, rename. With
foreign keys switched on, as this app does, SQLite deletes the old rows as
part of that DROP, and the deletes cascade -- wiping every simulation session
and learning record. A plain ADD COLUMN leaves the table alone.

Everyone has to sign in once more after this migration, because tokens issued
before it carry no stamp.

Revision ID: 7c1f0a9be2d4
Revises: 5dd1d5a6b873
"""

import secrets
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "7c1f0a9be2d4"
down_revision: Union[str, Sequence[str], None] = "5dd1d5a6b873"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        # Not "": Alembic misreads an empty default as a change, and would
        # propose rebuilding this table in every later autogenerate.
        sa.Column("session_stamp", sa.String(length=32), nullable=False, server_default="unset"),
    )
    connection = op.get_bind()
    for user_id in connection.scalars(sa.text("SELECT user_id FROM users")).all():
        connection.execute(
            sa.text("UPDATE users SET session_stamp = :stamp WHERE user_id = :user_id"),
            {"stamp": secrets.token_hex(16), "user_id": user_id},
        )

    op.create_table(
        "audit_logs",
        sa.Column("audit_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("actor_email", sa.String(length=255), nullable=False),
        sa.Column("action", sa.String(length=40), nullable=False),
        sa.Column("target_id", sa.Integer(), nullable=False),
        sa.Column("target_email", sa.String(length=255), nullable=False),
        sa.Column("detail", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["actor_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("audit_id"),
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    op.create_table(
        "password_reset_tokens",
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_hash"),
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])


def downgrade() -> None:
    op.drop_table("password_reset_tokens")
    op.drop_table("audit_logs")
    op.drop_column("users", "session_stamp")
