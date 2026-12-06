"""email otp verification and optional phone fields

Revision ID: 0003_email_otp_and_nullable_phone
Revises: 0002_full_platform_schema
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0003_email_otp_and_nullable_phone'
down_revision: Union[str, None] = '0002_full_platform_schema'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    with op.batch_alter_table('users') as batch_op:
        batch_op.alter_column('phone', existing_type=sa.String(length=32), nullable=True)
        batch_op.alter_column('phone_normalized', existing_type=sa.String(length=32), nullable=True)

    if 'email_verifications' not in tables:
        op.create_table(
            'email_verifications',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('attempt_id', sa.String(length=64), nullable=False),
            sa.Column('purpose', sa.String(length=32), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=True),
            sa.Column('email_normalized', sa.String(length=320), nullable=False),
            sa.Column('otp_hash', sa.String(length=128), nullable=False),
            sa.Column('attempts', sa.Integer(), nullable=False, server_default='0'),
            sa.Column('send_count', sa.Integer(), nullable=False, server_default='1'),
            sa.Column('last_sent_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('verified_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('proof_token_hash', sa.String(length=128), nullable=True),
            sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('ip_address', sa.String(length=64), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('attempt_id'),
        )
        op.create_index('ix_email_verifications_email_purpose', 'email_verifications', ['email_normalized', 'purpose'])
        op.create_index('ix_email_verifications_attempt', 'email_verifications', ['attempt_id'])


def downgrade() -> None:
    op.drop_table('email_verifications')
