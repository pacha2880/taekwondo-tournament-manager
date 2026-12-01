"""add forfeited_athlete_id to matches

Revision ID: e8f2b6c3a047
Revises: d4b7e2a9c561
Create Date: 2026-11-29 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e8f2b6c3a047'
down_revision: Union[str, Sequence[str], None] = 'd4b7e2a9c561'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('forfeited_athlete_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_matches_forfeited_athlete_id', 'athletes', ['forfeited_athlete_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('matches') as batch:
        batch.drop_constraint('fk_matches_forfeited_athlete_id', type_='foreignkey')
        batch.drop_column('forfeited_athlete_id')
