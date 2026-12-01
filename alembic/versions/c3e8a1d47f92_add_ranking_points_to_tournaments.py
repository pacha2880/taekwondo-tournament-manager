"""add ranking points to tournaments

Revision ID: c3e8a1d47f92
Revises: b8d4f2a65c17
Create Date: 2026-11-29 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3e8a1d47f92'
down_revision: Union[str, Sequence[str], None] = 'b8d4f2a65c17'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

POINTS = {
    'points_gold': 7,
    'points_silver': 3,
    'points_bronze': 1,
    'points_without_fight': 1,
    'points_festival': 7,
}


def upgrade() -> None:
    """Upgrade schema."""
    for name, default in POINTS.items():
        op.add_column('tournaments', sa.Column(name, sa.Integer(), nullable=False, server_default=str(default)))


def downgrade() -> None:
    """Downgrade schema."""
    for name in POINTS:
        op.drop_column('tournaments', name)
