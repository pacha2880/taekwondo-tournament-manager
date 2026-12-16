from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a7c2e9d4b813'
down_revision: Union[str, Sequence[str], None] = 'e3f9b1c7a254'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('registrations') as batch:
        batch.add_column(sa.Column('poomsae_absence', sa.String(length=20), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('registrations') as batch:
        batch.drop_column('poomsae_absence')
