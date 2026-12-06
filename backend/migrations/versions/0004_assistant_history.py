"""add ai_assistant_history table for persisted assistant turns

Revision ID: 0004_assistant_history
Revises: 0003_email_otp_and_nullable_phone
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0004_assistant_history'
down_revision: Union[str, None] = '0003_email_otp_and_nullable_phone'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if 'ai_assistant_history' not in tables:
        op.create_table(
            'ai_assistant_history',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('portfolio_id', sa.String(length=36), nullable=True),
            sa.Column('question', sa.Text(), nullable=False),
            sa.Column('answer', sa.Text(), nullable=False),
            sa.Column('mode', sa.String(length=64), nullable=False),
            sa.Column('tools_used_json', sa.Text(), nullable=False, server_default='[]'),
            sa.Column('disclaimer', sa.Text(), nullable=False, server_default=''),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_ai_assistant_history_user_id', 'ai_assistant_history', ['user_id'])
        op.create_index('ix_ai_assistant_history_portfolio_id', 'ai_assistant_history', ['portfolio_id'])
        op.create_index('ix_ai_assistant_history_created_at', 'ai_assistant_history', ['created_at'])
        op.create_index('ix_ai_assistant_history_user_created', 'ai_assistant_history', ['user_id', 'created_at'])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if 'ai_assistant_history' in set(inspector.get_table_names()):
        op.drop_index('ix_ai_assistant_history_user_created', table_name='ai_assistant_history')
        op.drop_index('ix_ai_assistant_history_created_at', table_name='ai_assistant_history')
        op.drop_index('ix_ai_assistant_history_portfolio_id', table_name='ai_assistant_history')
        op.drop_index('ix_ai_assistant_history_user_id', table_name='ai_assistant_history')
        op.drop_table('ai_assistant_history')
