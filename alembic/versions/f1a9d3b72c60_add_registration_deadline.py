from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'f1a9d3b72c60'
down_revision: Union[str, Sequence[str], None] = 'e5c7a3f90b18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == 'postgresql':
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE tournamentstatus ADD VALUE IF NOT EXISTS 'REGISTRATION_OPEN'")
            op.execute("ALTER TYPE tournamentstatus ADD VALUE IF NOT EXISTS 'WEIGH_IN'")
    op.add_column('tournaments', sa.Column('registration_deadline', sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column('tournaments', 'registration_deadline')
