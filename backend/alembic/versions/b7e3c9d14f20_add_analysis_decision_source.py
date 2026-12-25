"""add analysis decision source (decided_by, security rule, model verdict)

Revision ID: b7e3c9d14f20
Revises: a4d2e81c7b35
Create Date: 2026-12-26 12:00:00.000000

Records how each verdict was reached, so a stored confidence of 1.0 from a
security rule is never read as the model's (reports, history). Existing rows
keep NULL: unknown, not guessed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "b7e3c9d14f20"
down_revision: Union[str, Sequence[str], None] = "a4d2e81c7b35"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("analysis_results", schema=None) as batch_op:
        batch_op.add_column(sa.Column("decided_by", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("security_rule", sa.String(length=128), nullable=True))
        batch_op.add_column(sa.Column("model_prompt_type", sa.String(length=32), nullable=True))
        batch_op.add_column(sa.Column("model_confidence", sa.Float(), nullable=True))
        # Hand-written: autogenerate does not diff CHECK constraints.
        batch_op.create_check_constraint(
            "ck_analysis_decided_by_valid",
            "decided_by IS NULL OR decided_by IN ('model', 'rule', 'security-rule')",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("analysis_results", schema=None) as batch_op:
        batch_op.drop_constraint("ck_analysis_decided_by_valid", type_="check")
        batch_op.drop_column("model_confidence")
        batch_op.drop_column("model_prompt_type")
        batch_op.drop_column("security_rule")
        batch_op.drop_column("decided_by")
