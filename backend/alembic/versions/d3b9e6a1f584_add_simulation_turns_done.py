"""count the turns scanned in each simulation run

Revision ID: d3b9e6a1f584
Revises: c5d8f2a63e17
Create Date: 2027-01-01 12:00:00.000000

Lets the backend check that a run went through every turn before it is
completed. Existing rows keep NULL (not recorded) and are not changed.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "d3b9e6a1f584"
down_revision: Union[str, Sequence[str], None] = "c5d8f2a63e17"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table("simulation_sessions", schema=None) as batch_op:
        batch_op.add_column(sa.Column("turns_done", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("simulation_sessions", schema=None) as batch_op:
        batch_op.drop_column("turns_done")
