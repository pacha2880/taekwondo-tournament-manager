from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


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
    for name, default in POINTS.items():
        op.add_column('tournaments', sa.Column(name, sa.Integer(), nullable=False, server_default=str(default)))


def downgrade() -> None:
    for name in POINTS:
        op.drop_column('tournaments', name)
