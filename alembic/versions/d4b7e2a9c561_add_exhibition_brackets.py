from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd4b7e2a9c561'
down_revision: Union[str, Sequence[str], None] = 'c3e8a1d47f92'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('brackets') as batch:
        batch.add_column(sa.Column('tournament_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('name', sa.String(length=60), nullable=True))
        batch.create_foreign_key('fk_brackets_tournament_id', 'tournaments', ['tournament_id'], ['id'])
        batch.alter_column('category_id', existing_type=sa.Integer(), nullable=True)
    op.execute(
        "UPDATE brackets SET tournament_id = (SELECT tournament_id FROM categories WHERE categories.id = brackets.category_id)"
    )


def downgrade() -> None:
    exhibition = "SELECT id FROM brackets WHERE category_id IS NULL"
    op.execute(f"DELETE FROM round_scores WHERE match_id IN (SELECT id FROM matches WHERE bracket_id IN ({exhibition}))")
    op.execute(f"UPDATE matches SET next_match_id = NULL WHERE bracket_id IN ({exhibition})")
    op.execute(f"DELETE FROM matches WHERE bracket_id IN ({exhibition})")
    op.execute("DELETE FROM brackets WHERE category_id IS NULL")
    with op.batch_alter_table('brackets') as batch:
        batch.alter_column('category_id', existing_type=sa.Integer(), nullable=False)
        batch.drop_constraint('fk_brackets_tournament_id', type_='foreignkey')
        batch.drop_column('name')
        batch.drop_column('tournament_id')
