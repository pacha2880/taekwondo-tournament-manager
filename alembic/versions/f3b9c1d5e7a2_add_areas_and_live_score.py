"""add areas (tatamis) and, on matches, area assignment and live score

Revision ID: f3b9c1d5e7a2
Revises: e8f2b6c3a047
Create Date: 2026-11-30 23:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f3b9c1d5e7a2'
down_revision: Union[str, Sequence[str], None] = 'e8f2b6c3a047'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        'areas',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tournament_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=60), nullable=False),
        sa.Column('color', sa.String(length=7), nullable=False),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('tournament_id', 'name', name='uq_area_name'),
    )
    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('area_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('area_order', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('live_red_points', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('live_blue_points', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_matches_area_id', 'areas', ['area_id'], ['id'])


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('matches') as batch:
        batch.drop_constraint('fk_matches_area_id', type_='foreignkey')
        batch.drop_column('live_blue_points')
        batch.drop_column('live_red_points')
        batch.drop_column('area_order')
        batch.drop_column('area_id')
    op.drop_table('areas')
