"""add areas, the area of each category, and on matches the queue, phase, inspection and finish time

Revision ID: b2d7f4a91c38
Revises: e8f2b6c3a047
Create Date: 2026-12-04 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b2d7f4a91c38'
down_revision: Union[str, Sequence[str], None] = 'e8f2b6c3a047'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# SQLAlchemy guarda los NOMBRES del enum (en mayúscula).
match_phase = sa.Enum('PENDING', 'CALLED', 'READY', name='matchphase')

# Las mismas 2 áreas con que nace un torneo nuevo (app/services/queue.py); la migración no importa `app`. Solo para los
# torneos sin iniciar (`weigh_in` se guarda como REGISTRATION_OPEN): los iniciados no tienen cola.
DEFAULT_AREAS = [("Área 1", "#1E88E5"), ("Área 2", "#43A047")]


def upgrade() -> None:
    """Upgrade schema. Todo aditivo: tabla nueva y columnas opcionales o con valor por defecto."""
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
    with op.batch_alter_table('tournaments') as batch:
        batch.add_column(sa.Column('matches_start_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('match_duration_minutes', sa.Integer(), nullable=False, server_default='10'))
    with op.batch_alter_table('categories') as batch:
        batch.add_column(sa.Column('area_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_categories_area_id', 'areas', ['area_id'], ['id'])
    match_phase.create(op.get_bind(), checkfirst=True)
    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('area_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('queue_position', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('phase', match_phase, nullable=False, server_default='PENDING'))
        batch.add_column(sa.Column('red_inspected', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('blue_inspected', sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column('finished_at', sa.DateTime(), nullable=True))
        batch.create_foreign_key('fk_matches_area_id', 'areas', ['area_id'], ['id'])
    for name, color in DEFAULT_AREAS:
        op.execute(
            sa.text(
                "INSERT INTO areas (tournament_id, name, color) SELECT id, :name, :color FROM tournaments "
                "WHERE status IN ('DRAFT', 'REGISTRATION_OPEN')"
            ).bindparams(name=name, color=color)
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('matches') as batch:
        batch.drop_constraint('fk_matches_area_id', type_='foreignkey')
        batch.drop_column('finished_at')
        batch.drop_column('blue_inspected')
        batch.drop_column('red_inspected')
        batch.drop_column('phase')
        batch.drop_column('queue_position')
        batch.drop_column('area_id')
    match_phase.drop(op.get_bind(), checkfirst=True)
    with op.batch_alter_table('categories') as batch:
        batch.drop_constraint('fk_categories_area_id', type_='foreignkey')
        batch.drop_column('area_id')
    with op.batch_alter_table('tournaments') as batch:
        batch.drop_column('match_duration_minutes')
        batch.drop_column('matches_start_at')
    op.drop_table('areas')
