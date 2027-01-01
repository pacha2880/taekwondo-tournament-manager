from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b9e4c1f7d350'
down_revision: Union[str, Sequence[str], None] = 'a7c2e9d4b813'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('registrations') as batch:
        batch.add_column(sa.Column('club_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_registrations_club_id_clubs', 'clubs', ['club_id'], ['id'])
    op.execute('UPDATE registrations SET club_id = (SELECT club_id FROM athletes WHERE athletes.id = registrations.athlete_id)')


def downgrade() -> None:
    with op.batch_alter_table('registrations') as batch:
        batch.drop_constraint('fk_registrations_club_id_clubs', type_='foreignkey')
        batch.drop_column('club_id')
