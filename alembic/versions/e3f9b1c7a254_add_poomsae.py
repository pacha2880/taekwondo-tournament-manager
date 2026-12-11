"""add poomsae: discipline value, poomsae scores and their corrections, and the medal minimums of each grade group

Revision ID: e3f9b1c7a254
Revises: d8e3a5f1c724
Create Date: 2026-12-10 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e3f9b1c7a254'
down_revision: Union[str, Sequence[str], None] = 'd8e3a5f1c724'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

MEDAL_MINIMUMS = ('poomsae_min_gold', 'poomsae_min_silver', 'poomsae_min_bronze')


def upgrade() -> None:
    """Upgrade schema. Todo aditivo: un valor de enum, una tabla nueva y columnas opcionales. «Una inscripción por
    modalidad» no necesita nada en la base: la regla vive en el código, como la de «una por torneo»."""
    if op.get_bind().dialect.name == 'postgresql':
        # SQLAlchemy guarda los NOMBRES del enum. ADD VALUE no puede correr dentro de una transacción.
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE discipline ADD VALUE IF NOT EXISTS 'POOMSAE'")
    # En SQLite el enum es un VARCHAR sin CHECK: no hace falta nada.
    op.create_table(
        'poomsae_scores',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('registration_id', sa.Integer(), nullable=False),
        sa.Column('score', sa.Numeric(precision=6, scale=4), nullable=False),
        sa.Column('recorded_by', sa.String(length=60), nullable=False),
        sa.Column('recorded_at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['registration_id'], ['registrations.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('registration_id'),
    )
    op.create_table(
        'poomsae_score_corrections',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('registration_id', sa.Integer(), nullable=False),
        sa.Column('corrected_by', sa.String(length=60), nullable=False),
        sa.Column('corrected_at', sa.DateTime(), nullable=False),
        sa.Column('previous_score', sa.Numeric(precision=6, scale=4), nullable=False),
        sa.ForeignKeyConstraint(['registration_id'], ['registrations.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_poomsae_score_corrections_registration_id', 'poomsae_score_corrections', ['registration_id'])
    with op.batch_alter_table('grade_groups') as batch:
        for column in MEDAL_MINIMUMS:
            batch.add_column(sa.Column(column, sa.Numeric(precision=6, scale=4), nullable=True))


def downgrade() -> None:
    """Downgrade schema. El código ≤ 0.13.x no sabe leer una categoría de poomsae: se borran con sus inscripciones. El
    valor `POOMSAE` del enum queda: Postgres no permite borrar un valor de un enum."""
    with op.batch_alter_table('grade_groups') as batch:
        for column in reversed(MEDAL_MINIMUMS):
            batch.drop_column(column)
    op.drop_index('ix_poomsae_score_corrections_registration_id', table_name='poomsae_score_corrections')
    op.drop_table('poomsae_score_corrections')
    op.drop_table('poomsae_scores')
    op.execute("DELETE FROM registrations WHERE category_id IN (SELECT id FROM categories WHERE discipline = 'POOMSAE')")
    op.execute("DELETE FROM categories WHERE discipline = 'POOMSAE'")
