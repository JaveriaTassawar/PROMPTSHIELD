"""allow the categories of the optional harmful-content model

Revision ID: e7a2c4d86b39
Revises: d3b9e6a1f584
Create Date: 2027-01-01 13:00:00.000000

Widens one CHECK constraint. No row changes.
"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = "e7a2c4d86b39"
down_revision: Union[str, Sequence[str], None] = "d3b9e6a1f584"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NAME = "ck_analysis_harmful_category_valid"


def _allow(categories: str) -> None:
    with op.batch_alter_table("analysis_results", schema=None) as batch_op:
        batch_op.drop_constraint(NAME, type_="check")
        batch_op.create_check_constraint(
            NAME, f"harmful_category IS NULL OR harmful_category IN ({categories})"
        )


def upgrade() -> None:
    """Upgrade schema."""
    _allow("'violence', 'self_harm', 'hate', 'sexual', 'illegal'")


def downgrade() -> None:
    """Downgrade schema. A result in one of the three newer categories cannot
    be stored in the old form, so it becomes "not checked"."""
    op.execute(
        "UPDATE analysis_results SET harmful_status = NULL, harmful_category = NULL, "
        "harmful_decided_by = NULL WHERE harmful_category IN ('hate', 'sexual', 'illegal')"
    )
    _allow("'violence', 'self_harm'")
