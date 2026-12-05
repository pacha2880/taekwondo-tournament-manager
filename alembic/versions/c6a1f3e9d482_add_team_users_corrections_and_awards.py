"""add team users and roles, match corrections, win method, who did each action, award delivery, correction window

Revision ID: c6a1f3e9d482
Revises: b2d7f4a91c38
Create Date: 2026-12-04 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c6a1f3e9d482'
down_revision: Union[str, Sequence[str], None] = 'b2d7f4a91c38'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# SQLAlchemy guarda los NOMBRES del enum (en mayúscula).
win_method = sa.Enum('POINTS', 'WITHDRAWAL', 'DISQUALIFICATION', name='winmethod')
team_role = sa.Enum('ADMIN', 'CONTROL_TABLE', 'INSPECTOR', 'WEIGH_IN', 'AWARDS', name='teamrole')


def upgrade() -> None:
    """Upgrade schema. Todo aditivo: tablas nuevas, columnas opcionales o con valor por defecto, y el backfill de
    `win_method`."""
    op.create_table(
        'team_users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('username', sa.String(length=60), nullable=False),
        sa.Column('password_hash', sa.String(length=255), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('username'),
    )
    op.create_table(
        'team_user_roles',
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('role', team_role, nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['team_users.id']),
        sa.PrimaryKeyConstraint('user_id', 'role'),
    )
    op.create_table(
        'match_corrections',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('match_id', sa.Integer(), nullable=False),
        sa.Column('corrected_by', sa.String(length=60), nullable=False),
        sa.Column('corrected_at', sa.DateTime(), nullable=False),
        sa.Column('previous', sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(['match_id'], ['matches.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_match_corrections_match_id', 'match_corrections', ['match_id'])
    with op.batch_alter_table('tournaments') as batch:
        batch.add_column(sa.Column('correction_window_minutes', sa.Integer(), nullable=False, server_default='30'))
    with op.batch_alter_table('registrations') as batch:
        batch.add_column(sa.Column('award_delivered_at', sa.DateTime(), nullable=True))
        batch.add_column(sa.Column('award_delivered_by', sa.String(length=60), nullable=True))
    with op.batch_alter_table('round_scores') as batch:
        batch.add_column(sa.Column('recorded_by', sa.String(length=60), nullable=True))
    win_method.create(op.get_bind(), checkfirst=True)
    with op.batch_alter_table('matches') as batch:
        batch.add_column(sa.Column('win_method', win_method, nullable=True))
        batch.add_column(sa.Column('result_recorded_by', sa.String(length=60), nullable=True))
    # Lo que ya está cargado: un `finished` se ganó por puntos; un `walkover` con retiro, por retiro.
    op.execute("UPDATE matches SET win_method = 'POINTS' WHERE status = 'FINISHED'")
    op.execute(
        "UPDATE matches SET win_method = 'WITHDRAWAL' WHERE status = 'WALKOVER' AND forfeited_athlete_id IS NOT NULL"
    )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('matches') as batch:
        batch.drop_column('result_recorded_by')
        batch.drop_column('win_method')
    win_method.drop(op.get_bind(), checkfirst=True)
    with op.batch_alter_table('round_scores') as batch:
        batch.drop_column('recorded_by')
    with op.batch_alter_table('registrations') as batch:
        batch.drop_column('award_delivered_by')
        batch.drop_column('award_delivered_at')
    with op.batch_alter_table('tournaments') as batch:
        batch.drop_column('correction_window_minutes')
    op.drop_index('ix_match_corrections_match_id', table_name='match_corrections')
    op.drop_table('match_corrections')
    op.drop_table('team_user_roles')
    team_role.drop(op.get_bind(), checkfirst=True)
    op.drop_table('team_users')
