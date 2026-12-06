"""full platform schema

Revision ID: 0002_full_platform_schema
Revises: 0001_initial_auth
Create Date: 2026-12-05
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '0002_full_platform_schema'
down_revision: Union[str, None] = '0001_initial_auth'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _existing_columns(table_name: str) -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if not inspector.has_table(table_name):
        return set()
    return {col['name'] for col in inspector.get_columns(table_name)}


def _existing_tables() -> set[str]:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    return set(inspector.get_table_names())


def upgrade() -> None:
    tables = _existing_tables()

    user_cols = _existing_columns('users')
    if 'country_code' not in user_cols:
        op.add_column('users', sa.Column('country_code', sa.String(length=8), nullable=True))
    if 'avatar_url' not in user_cols:
        op.add_column('users', sa.Column('avatar_url', sa.String(length=512), nullable=True))
    if 'pending_email' not in user_cols:
        op.add_column('users', sa.Column('pending_email', sa.String(length=320), nullable=True))
    if 'password_reset_token_hash' not in user_cols:
        op.add_column('users', sa.Column('password_reset_token_hash', sa.String(length=128), nullable=True))
    if 'password_reset_expires_at' not in user_cols:
        op.add_column('users', sa.Column('password_reset_expires_at', sa.DateTime(timezone=True), nullable=True))
    if 'is_active' not in user_cols:
        op.add_column('users', sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.true()))
    if 'deleted_at' not in user_cols:
        op.add_column('users', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True))

    session_cols = _existing_columns('user_sessions')
    if 'last_used_at' not in session_cols:
        op.add_column('user_sessions', sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True))

    audit_cols = _existing_columns('audit_logs')
    if 'ip_address' not in audit_cols:
        op.add_column('audit_logs', sa.Column('ip_address', sa.String(length=64), nullable=True))

    if 'user_preferences' not in tables:
        op.create_table(
            'user_preferences',
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('theme', sa.String(length=16), nullable=False, server_default='dark'),
            sa.Column('number_format', sa.String(length=16), nullable=False, server_default='standard'),
            sa.Column('privacy_hide_balances', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('email_alerts', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('price_alerts', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('market_alerts', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('security_alerts', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('news_alerts', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('default_portfolio_id', sa.String(length=36), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('user_id'),
        )

    if 'phone_verifications' not in tables:
        op.create_table(
            'phone_verifications',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('attempt_id', sa.String(length=64), nullable=False),
            sa.Column('purpose', sa.String(length=32), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=True),
            sa.Column('phone_normalized', sa.String(length=32), nullable=False),
            sa.Column('provider', sa.String(length=32), nullable=False),
            sa.Column('provider_sid', sa.String(length=128), nullable=True),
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
        op.create_index('ix_phone_verifications_phone_purpose', 'phone_verifications', ['phone_normalized', 'purpose'])
        op.create_index('ix_phone_verifications_attempt', 'phone_verifications', ['attempt_id'])

    if 'portfolios' not in tables:
        op.create_table(
            'portfolios',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('name', sa.String(length=80), nullable=False),
            sa.Column('description', sa.String(length=255), nullable=True),
            sa.Column('is_default', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('user_id', 'name', name='uq_portfolio_user_name'),
        )
        op.create_index('ix_portfolios_user_id', 'portfolios', ['user_id'])

    if 'assets' not in tables:
        op.create_table(
            'assets',
            sa.Column('id', sa.String(length=64), nullable=False),
            sa.Column('symbol', sa.String(length=16), nullable=False),
            sa.Column('name', sa.String(length=120), nullable=False),
            sa.Column('coingecko_id', sa.String(length=64), nullable=False),
            sa.Column('image_url', sa.String(length=512), nullable=True),
            sa.Column('market_cap_rank', sa.Integer(), nullable=True),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('coingecko_id'),
        )
        op.create_index('ix_assets_symbol', 'assets', ['symbol'])

    if 'transactions' not in tables:
        op.create_table(
            'transactions',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('portfolio_id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('asset_id', sa.String(length=64), nullable=False),
            sa.Column('asset_symbol', sa.String(length=16), nullable=False),
            sa.Column('asset_name', sa.String(length=120), nullable=False),
            sa.Column('transaction_type', sa.String(length=16), nullable=False),
            sa.Column('quantity', sa.Numeric(precision=28, scale=12), nullable=False),
            sa.Column('unit_price_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('fee_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('quote_currency', sa.String(length=3), nullable=False),
            sa.Column('original_unit_price', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('original_fee', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('fx_rate_to_usd', sa.Numeric(precision=18, scale=8), nullable=False),
            sa.Column('occurred_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('exchange', sa.String(length=80), nullable=True),
            sa.Column('notes', sa.Text(), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_transactions_portfolio_occurred', 'transactions', ['portfolio_id', 'occurred_at'])
        op.create_index('ix_transactions_user_asset', 'transactions', ['user_id', 'asset_id'])

    if 'watchlists' not in tables:
        op.create_table(
            'watchlists',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('name', sa.String(length=80), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_watchlists_user_id', 'watchlists', ['user_id'])

    if 'watchlist_items' not in tables:
        op.create_table(
            'watchlist_items',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('watchlist_id', sa.String(length=36), nullable=False),
            sa.Column('asset_id', sa.String(length=64), nullable=False),
            sa.Column('symbol', sa.String(length=16), nullable=False),
            sa.Column('name', sa.String(length=120), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['watchlist_id'], ['watchlists.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('watchlist_id', 'asset_id', name='uq_watchlist_asset'),
        )

    if 'market_snapshots' not in tables:
        op.create_table(
            'market_snapshots',
            sa.Column('asset_id', sa.String(length=64), nullable=False),
            sa.Column('symbol', sa.String(length=16), nullable=False),
            sa.Column('name', sa.String(length=120), nullable=False),
            sa.Column('image_url', sa.String(length=512), nullable=True),
            sa.Column('price_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('change_24h_pct', sa.Float(), nullable=False),
            sa.Column('high_24h_usd', sa.Numeric(precision=24, scale=8), nullable=True),
            sa.Column('low_24h_usd', sa.Numeric(precision=24, scale=8), nullable=True),
            sa.Column('market_cap_usd', sa.Numeric(precision=28, scale=2), nullable=True),
            sa.Column('volume_24h_usd', sa.Numeric(precision=28, scale=2), nullable=True),
            sa.Column('circulating_supply', sa.Numeric(precision=28, scale=4), nullable=True),
            sa.Column('total_supply', sa.Numeric(precision=28, scale=4), nullable=True),
            sa.Column('market_cap_rank', sa.Integer(), nullable=True),
            sa.Column('sparkline_json', sa.Text(), nullable=True),
            sa.Column('source', sa.String(length=64), nullable=False),
            sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('asset_id'),
        )
        op.create_index('ix_market_snapshots_symbol', 'market_snapshots', ['symbol'])
        op.create_index('ix_market_snapshots_fetched_at', 'market_snapshots', ['fetched_at'])

    if 'price_history' not in tables:
        op.create_table(
            'price_history',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('asset_id', sa.String(length=64), nullable=False),
            sa.Column('vs_currency', sa.String(length=8), nullable=False),
            sa.Column('timestamp', sa.DateTime(timezone=True), nullable=False),
            sa.Column('price', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('volume', sa.Numeric(precision=28, scale=2), nullable=True),
            sa.Column('market_cap', sa.Numeric(precision=28, scale=2), nullable=True),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('asset_id', 'vs_currency', 'timestamp', name='uq_price_history_point'),
        )
        op.create_index('ix_price_history_asset_ts', 'price_history', ['asset_id', 'timestamp'])

    if 'exchange_rates' not in tables:
        op.create_table(
            'exchange_rates',
            sa.Column('base_currency', sa.String(length=3), nullable=False),
            sa.Column('target_currency', sa.String(length=3), nullable=False),
            sa.Column('rate', sa.Numeric(precision=18, scale=8), nullable=False),
            sa.Column('source', sa.String(length=64), nullable=False),
            sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('base_currency', 'target_currency'),
        )

    if 'alerts' not in tables:
        op.create_table(
            'alerts',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('asset_id', sa.String(length=64), nullable=True),
            sa.Column('symbol', sa.String(length=16), nullable=True),
            sa.Column('alert_type', sa.String(length=32), nullable=False),
            sa.Column('threshold_value', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('currency', sa.String(length=3), nullable=False),
            sa.Column('is_enabled', sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column('cooldown_minutes', sa.Integer(), nullable=False, server_default='60'),
            sa.Column('last_triggered_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_alerts_user_id', 'alerts', ['user_id'])

    if 'notifications' not in tables:
        op.create_table(
            'notifications',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('category', sa.String(length=32), nullable=False),
            sa.Column('title', sa.String(length=160), nullable=False),
            sa.Column('message', sa.Text(), nullable=False),
            sa.Column('metadata_json', sa.Text(), nullable=True),
            sa.Column('is_read', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_notifications_user_created', 'notifications', ['user_id', 'created_at'])

    if 'model_versions' not in tables:
        op.create_table(
            'model_versions',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('asset_id', sa.String(length=64), nullable=False),
            sa.Column('model_name', sa.String(length=64), nullable=False),
            sa.Column('version_tag', sa.String(length=64), nullable=False),
            sa.Column('horizon_days', sa.Integer(), nullable=False),
            sa.Column('mae', sa.Float(), nullable=False),
            sa.Column('rmse', sa.Float(), nullable=False),
            sa.Column('mape', sa.Float(), nullable=False),
            sa.Column('directional_accuracy', sa.Float(), nullable=False),
            sa.Column('baseline_mae', sa.Float(), nullable=False),
            sa.Column('baseline_rmse', sa.Float(), nullable=False),
            sa.Column('feature_importance_json', sa.Text(), nullable=False),
            sa.Column('training_window_days', sa.Integer(), nullable=False),
            sa.Column('trained_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_model_versions_asset_id', 'model_versions', ['asset_id'])

    if 'predictions' not in tables:
        op.create_table(
            'predictions',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('model_version_id', sa.String(length=36), nullable=False),
            sa.Column('asset_id', sa.String(length=64), nullable=False),
            sa.Column('horizon_days', sa.Integer(), nullable=False),
            sa.Column('current_price_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('predicted_price_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('lower_bound_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('upper_bound_usd', sa.Numeric(precision=24, scale=8), nullable=False),
            sa.Column('predicted_return_pct', sa.Float(), nullable=False),
            sa.Column('predicted_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('target_date', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['model_version_id'], ['model_versions.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_predictions_asset_id', 'predictions', ['asset_id'])

    if 'risk_snapshots' not in tables:
        op.create_table(
            'risk_snapshots',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('portfolio_id', sa.String(length=36), nullable=False),
            sa.Column('risk_score', sa.Integer(), nullable=False),
            sa.Column('metrics_json', sa.Text(), nullable=False),
            sa.Column('assumptions_json', sa.Text(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'optimization_runs' not in tables:
        op.create_table(
            'optimization_runs',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('portfolio_id', sa.String(length=36), nullable=False),
            sa.Column('objective', sa.String(length=32), nullable=False),
            sa.Column('result_json', sa.Text(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='CASCADE'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'news_articles' not in tables:
        op.create_table(
            'news_articles',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('external_id', sa.String(length=128), nullable=False),
            sa.Column('title', sa.String(length=400), nullable=False),
            sa.Column('source', sa.String(length=120), nullable=False),
            sa.Column('author', sa.String(length=120), nullable=True),
            sa.Column('url', sa.String(length=1000), nullable=False),
            sa.Column('summary', sa.Text(), nullable=False),
            sa.Column('published_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('currencies_json', sa.Text(), nullable=False),
            sa.Column('fetched_at', sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('external_id'),
            sa.UniqueConstraint('url'),
        )
        op.create_index('ix_news_articles_published_at', 'news_articles', ['published_at'])

    if 'sentiment_results' not in tables:
        op.create_table(
            'sentiment_results',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('article_id', sa.String(length=36), nullable=False),
            sa.Column('label', sa.String(length=16), nullable=False),
            sa.Column('score', sa.Float(), nullable=False),
            sa.Column('model_name', sa.String(length=80), nullable=False),
            sa.Column('analyzed_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['article_id'], ['news_articles.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
            sa.UniqueConstraint('article_id'),
        )

    if 'investment_goals' not in tables:
        op.create_table(
            'investment_goals',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('portfolio_id', sa.String(length=36), nullable=True),
            sa.Column('title', sa.String(length=120), nullable=False),
            sa.Column('target_amount_usd', sa.Numeric(precision=24, scale=2), nullable=False),
            sa.Column('monthly_contribution_usd', sa.Numeric(precision=24, scale=2), nullable=False),
            sa.Column('target_date', sa.DateTime(timezone=True), nullable=False),
            sa.Column('expected_annual_return_pct', sa.Float(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_investment_goals_user_id', 'investment_goals', ['user_id'])

    if 'reports' not in tables:
        op.create_table(
            'reports',
            sa.Column('id', sa.String(length=36), nullable=False),
            sa.Column('user_id', sa.String(length=36), nullable=False),
            sa.Column('portfolio_id', sa.String(length=36), nullable=True),
            sa.Column('report_type', sa.String(length=32), nullable=False),
            sa.Column('format', sa.String(length=16), nullable=False),
            sa.Column('title', sa.String(length=160), nullable=False),
            sa.Column('summary_json', sa.Text(), nullable=False),
            sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(['portfolio_id'], ['portfolios.id'], ondelete='SET NULL'),
            sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
            sa.PrimaryKeyConstraint('id'),
        )
        op.create_index('ix_reports_user_id', 'reports', ['user_id'])


def downgrade() -> None:
    for table in [
        'reports', 'investment_goals', 'sentiment_results', 'news_articles',
        'optimization_runs', 'risk_snapshots', 'predictions', 'model_versions',
        'notifications', 'alerts', 'exchange_rates', 'price_history',
        'market_snapshots', 'watchlist_items', 'watchlists', 'transactions',
        'assets', 'portfolios', 'phone_verifications', 'user_preferences',
    ]:
        op.drop_table(table)
