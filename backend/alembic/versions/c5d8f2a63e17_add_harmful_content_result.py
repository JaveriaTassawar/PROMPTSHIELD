"""add the harmful-content result to analysis_results

Revision ID: c5d8f2a63e17
Revises: b7e3c9d14f20
Create Date: 2026-12-30 23:50:00.000000

Separate from the injection class. Existing rows keep NULL: not checked.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "c5d8f2a63e17"
down_revision: Union[str, Sequence[str], None] = "b7e3c9d14f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("analysis_results", schema=None) as batch_op:
        batch_op.add_column(sa.Column("harmful_status", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("harmful_category", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("harmful_decided_by", sa.String(length=16), nullable=True))
        # Hand-written: autogenerate does not diff CHECK constraints.
        batch_op.create_check_constraint(
            "ck_analysis_harmful_status_valid",
            "harmful_status IS NULL OR harmful_status IN ('flagged', 'not_flagged', 'unavailable')",
        )
        batch_op.create_check_constraint(
            "ck_analysis_harmful_category_valid",
            "harmful_category IS NULL OR harmful_category IN ('violence', 'self_harm')",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("analysis_results", schema=None) as batch_op:
        batch_op.drop_constraint("ck_analysis_harmful_category_valid", type_="check")
        batch_op.drop_constraint("ck_analysis_harmful_status_valid", type_="check")
        batch_op.drop_column("harmful_decided_by")
        batch_op.drop_column("harmful_category")
        batch_op.drop_column("harmful_status")
