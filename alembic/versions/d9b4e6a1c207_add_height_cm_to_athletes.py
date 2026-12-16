from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd9b4e6a1c207'
down_revision: Union[str, Sequence[str], None] = 'c3a8f1d27e94'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('athletes', sa.Column('height_cm', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('athletes', 'height_cm')
