from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd8e3a5f1c724'
down_revision: Union[str, Sequence[str], None] = 'c6a1f3e9d482'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

outbox_status = sa.Enum('PENDING', 'SENT', 'FAILED', 'HELD', name='outboxstatus')


def upgrade() -> None:
    op.create_table(
        'accounts',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('firebase_uid', sa.String(length=128), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('firebase_uid'),
    )
    op.create_table(
        'outbox_emails',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('tournament_id', sa.Integer(), nullable=False),
        sa.Column('account_id', sa.Integer(), nullable=True),
        sa.Column('to_email', sa.String(length=254), nullable=False),
        sa.Column('subject', sa.String(length=200), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('status', outbox_status, nullable=False),
        sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('last_error', sa.String(length=500), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('sent_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['tournament_id'], ['tournaments.id']),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_outbox_emails_tournament_id', 'outbox_emails', ['tournament_id'])
    with op.batch_alter_table('athletes') as batch:
        batch.add_column(sa.Column('account_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_athletes_account_id_accounts', 'accounts', ['account_id'], ['id'])
        batch.create_index('ix_athletes_account_id', ['account_id'])
    with op.batch_alter_table('registrations') as batch:
        batch.add_column(sa.Column('registered_by_account_id', sa.Integer(), nullable=True))
        batch.create_foreign_key(
            'fk_registrations_registered_by_account_id_accounts', 'accounts', ['registered_by_account_id'], ['id']
        )
    with op.batch_alter_table('tournaments') as batch:
        batch.add_column(sa.Column('closing_emails_queued_at', sa.DateTime(), nullable=True))
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    op.execute(
        sa.text(
            "UPDATE tournaments SET closing_emails_queued_at = :now WHERE status IN ('IN_PROGRESS', 'FINISHED') "
            "OR (status = 'REGISTRATION_OPEN' AND registration_deadline <= :now)"
        ).bindparams(now=now)
    )


def downgrade() -> None:
    with op.batch_alter_table('tournaments') as batch:
        batch.drop_column('closing_emails_queued_at')
    with op.batch_alter_table('registrations') as batch:
        batch.drop_constraint('fk_registrations_registered_by_account_id_accounts', type_='foreignkey')
        batch.drop_column('registered_by_account_id')
    with op.batch_alter_table('athletes') as batch:
        batch.drop_index('ix_athletes_account_id')
        batch.drop_constraint('fk_athletes_account_id_accounts', type_='foreignkey')
        batch.drop_column('account_id')
    op.drop_index('ix_outbox_emails_tournament_id', table_name='outbox_emails')
    op.drop_table('outbox_emails')
    outbox_status.drop(op.get_bind(), checkfirst=True)
    op.drop_table('accounts')
