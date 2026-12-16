from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd63c6c668bd4'
down_revision: Union[str, Sequence[str], None] = '10c0a6918c73'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('categories', sa.Column('min_weight', sa.Float(), nullable=True))
    op.add_column('categories', sa.Column('max_weight', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('categories', 'max_weight')
    op.drop_column('categories', 'min_weight')
