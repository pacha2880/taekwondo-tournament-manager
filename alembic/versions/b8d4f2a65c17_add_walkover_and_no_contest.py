from typing import Sequence, Union

from alembic import op


revision: str = 'b8d4f2a65c17'
down_revision: Union[str, Sequence[str], None] = 'a7c2e41d9b35'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name == 'postgresql':
        with op.get_context().autocommit_block():
            op.execute("ALTER TYPE matchstatus ADD VALUE IF NOT EXISTS 'WALKOVER'")
            op.execute("ALTER TYPE matchstatus ADD VALUE IF NOT EXISTS 'NO_CONTEST'")


def downgrade() -> None:
    pass
