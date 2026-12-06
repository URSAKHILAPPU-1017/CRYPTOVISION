from functools import lru_cache
import os
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = Path(__file__).resolve().parents[3]
ROOT_ENV_FILE = ROOT_DIR / '.env'
BACKEND_ENV_FILE = BACKEND_DIR / '.env'

PLACEHOLDER_SECRETS = {
    '',
    'YOUR_DATABASE_URL',
    'YOUR_DATABASE_PASSWORD',
    'YOUR_EMAIL_API_KEY',
    'YOUR_VERIFIED_SENDER',
    'READ_FROM_LOCAL_BACKEND_ENV',
    'change-me',
    'changeme',
    'replace-with-a-long-random-secret-at-least-32-chars',
}


def is_placeholder_secret(value: str | None) -> bool:
    cleaned = (value or '').strip()
    if not cleaned:
        return True
    upper = cleaned.upper()
    return cleaned in PLACEHOLDER_SECRETS or upper.startswith('YOUR_') or upper.startswith('CHANGE_ME') or upper.startswith('REPLACE-WITH-')


def build_postgres_url(
    *,
    host: str,
    port: int = 5432,
    database: str = 'neondb',
    username: str,
    password: str,
    sslmode: str = 'require',
) -> URL:
    """Construct a PostgreSQL SQLAlchemy URL safely using URL.create() so special characters never break parsing."""
    query = {'sslmode': sslmode} if sslmode else {}
    return URL.create(
        drivername='postgresql+psycopg',
        username=username,
        password=password,
        host=host,
        port=int(port),
        database=database,
        query=query,
    )


class Settings(BaseSettings):
    app_name: str = 'Crypto Vision API'
    environment: str = 'development'

    # Authoritative PostgreSQL / local development connection URI
    database_url: str | None = None
    # Optional direct (unpooled) connection URI for Alembic migrations
    direct_url: str | None = None
    database_url_unpooled: str | None = None
    db_ssl_mode: str | None = None
    db_pool_mode: Literal['auto', 'pooled', 'nullpool'] = 'auto'
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_pool_timeout: int = 10
    db_pool_recycle: int = 300
    db_connect_timeout: int = 10

    jwt_secret_key: str = 'change-me-in-development-at-least-32-chars'
    api_prefix: str = '/api/v1'
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    frontend_url: str = 'http://localhost:3000'
    backend_url: str = 'http://localhost:8000'
    cors_origins: str = 'http://localhost:3000,http://127.0.0.1:3000'
    cookie_secure: bool = False
    cookie_samesite: Literal['lax', 'strict', 'none'] = 'lax'

    # Email OTP provider settings (active verification method)
    email_provider: str = 'resend'
    email_api_key: str | None = None
    email_provider_api_key: str | None = None
    email_from_address: str = 'no-reply@cryptovision.app'
    email_from_name: str = 'CRYPTO VISION'
    email_from: str | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True

    # SMS OTP disabled in active phase (preserved for future optional release)
    sms_verification_enabled: bool = False
    sms_provider: str = 'twilio_verify'
    twilio_account_sid: str | None = None
    twilio_auth_token: str | None = None
    twilio_verify_service_sid: str | None = None

    coingecko_api_key: str | None = None
    exchange_rate_api_key: str | None = None
    news_api_key: str | None = None
    cryptopanic_api_key: str | None = None
    llm_api_key: str | None = None
    llm_provider: str = 'gemini'
    llm_model: str = 'gemini-2.0-flash'

    enable_background_alert_worker: bool = False
    alert_worker_interval_seconds: int = 120
    cron_secret: str | None = None

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV_FILE), str(BACKEND_ENV_FILE)),
        env_file_encoding='utf-8',
        extra='ignore',
    )

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == 'production'

    @property
    def is_serverless(self) -> bool:
        return os.getenv('VERCEL') == '1' or bool(os.getenv('AWS_LAMBDA_FUNCTION_NAME'))

    @property
    def use_null_pool(self) -> bool:
        if self.db_pool_mode == 'nullpool':
            return True
        if self.db_pool_mode == 'pooled':
            return False
        return self.is_serverless

    @property
    def sqlalchemy_url(self) -> URL:
        raw = (self.database_url or '').strip()
        if raw and not is_placeholder_secret(raw):
            if raw.startswith('postgres://'):
                raw = 'postgresql+psycopg://' + raw[len('postgres://'):]
            elif raw.startswith('postgresql://'):
                raw = 'postgresql+psycopg://' + raw[len('postgresql://'):]
            return make_url(raw)

        # Sentinel non-SQLite PostgreSQL URL prevents silent SQLite fallback when DATABASE_URL is missing
        return URL.create(
            drivername='postgresql+psycopg',
            username='unconfigured',
            host='unconfigured-database.invalid',
            port=5432,
            database='postgres',
        )

    @property
    def migration_sqlalchemy_url(self) -> URL:
        """Prefer unpooled direct PostgreSQL URL for Alembic DDL when supplied; otherwise use DATABASE_URL."""
        for candidate in (self.direct_url, self.database_url_unpooled):
            raw = (candidate or '').strip()
            if raw and not is_placeholder_secret(raw):
                if raw.startswith('postgres://'):
                    raw = 'postgresql+psycopg://' + raw[len('postgres://'):]
                elif raw.startswith('postgresql://'):
                    raw = 'postgresql+psycopg://' + raw[len('postgresql://'):]
                return make_url(raw)
        return self.sqlalchemy_url

    @property
    def is_sqlite(self) -> bool:
        return self.sqlalchemy_url.get_backend_name() == 'sqlite'

    @property
    def db_config_issues(self) -> list[str]:
        issues: list[str] = []
        raw = (self.database_url or '').strip()
        if not raw or is_placeholder_secret(raw):
            issues.append('DATABASE_URL (missing or placeholder)')
            return issues
        try:
            parsed = self.sqlalchemy_url
        except Exception as exc:
            issues.append(f'DATABASE_URL (invalid format: {type(exc).__name__})')
            return issues

        backend = parsed.get_backend_name()
        if backend == 'sqlite':
            if self.is_production or self.is_serverless:
                issues.append('DATABASE_URL (SQLite is not permitted in production or serverless environments)')
            return issues

        if is_placeholder_secret(parsed.host):
            issues.append('DATABASE_URL host')
        if is_placeholder_secret(parsed.password):
            issues.append('DATABASE_URL password')
        return issues

    @property
    def effective_email_api_key(self) -> str | None:
        return self.email_api_key or self.email_provider_api_key

    @property
    def effective_sender_address(self) -> str:
        raw = (self.email_from or self.email_from_address or '').strip()
        if '<' in raw and '>' in raw:
            return raw.split('<', 1)[1].split('>', 1)[0].strip()
        return raw

    @property
    def effective_email_sender(self) -> str:
        addr = self.effective_sender_address
        name = (self.email_from_name or 'CRYPTO VISION').strip()
        return f'{name} <{addr}>' if addr else ''

    @property
    def email_missing_variables(self) -> list[str]:
        missing: list[str] = []
        provider = (self.email_provider or '').strip().lower()
        if not provider:
            missing.append('EMAIL_PROVIDER')
            return missing
        sender = self.effective_sender_address
        if is_placeholder_secret(sender) or '@' not in sender:
            missing.append('EMAIL_FROM_ADDRESS')
        if provider == 'resend':
            if is_placeholder_secret(self.effective_email_api_key):
                missing.append('EMAIL_API_KEY')
        elif provider == 'smtp':
            if is_placeholder_secret(self.smtp_host):
                missing.append('SMTP_HOST')
            if is_placeholder_secret(self.smtp_username):
                missing.append('SMTP_USERNAME')
            if is_placeholder_secret(self.smtp_password) and is_placeholder_secret(self.effective_email_api_key):
                missing.append('SMTP_PASSWORD')
        else:
            missing.append(f'EMAIL_PROVIDER (unsupported: {provider}; use resend or smtp)')
        return missing

    @property
    def email_configured(self) -> bool:
        return len(self.email_missing_variables) == 0

    @property
    def allowed_origins(self) -> list[str]:
        origins = [item.strip() for item in self.cors_origins.split(',') if item.strip()]
        if self.frontend_url and self.frontend_url.strip() not in origins:
            origins.append(self.frontend_url.strip())
        return origins

    @property
    def sms_configured(self) -> bool:
        return (
            self.sms_verification_enabled
            and self.sms_provider.lower() == 'twilio_verify'
            and bool(self.twilio_account_sid and self.twilio_auth_token and self.twilio_verify_service_sid)
        )


def get_email_config_diagnostics(settings: Settings | None = None) -> dict[str, object]:
    cfg = settings or get_settings()
    env_files = [
        label
        for label, path in [('root .env', ROOT_ENV_FILE), ('backend/.env', BACKEND_ENV_FILE)]
        if path.exists()
    ]
    missing = cfg.email_missing_variables
    configured = len(missing) == 0
    provider = (cfg.email_provider or '').strip().lower() or 'unset'
    if configured:
        message = f'Email provider "{provider}" is configured (sender: {cfg.effective_email_sender}).'
    else:
        message = (
            f'Email provider "{provider}" is not configured. Missing required backend environment variable(s): '
            f'{", ".join(missing)}.'
        )
    return {
        'configured': configured,
        'provider': provider,
        'sender': cfg.effective_email_sender,
        'missing_variables': missing,
        'env_files_loaded': env_files,
        'message': message,
    }


def get_database_config_diagnostics(settings: Settings | None = None) -> dict[str, object]:
    cfg = settings or get_settings()
    env_files = [
        label
        for label, path in [('root .env', ROOT_ENV_FILE), ('backend/.env', BACKEND_ENV_FILE)]
        if path.exists()
    ]
    issues = cfg.db_config_issues
    try:
        url = cfg.sqlalchemy_url
        dialect = url.get_backend_name()
        host = url.host or ('local-sqlite' if dialect == 'sqlite' else None)
        port = url.port
        database = url.database
        user = url.username
        pw_ok = not is_placeholder_secret(url.password) if dialect != 'sqlite' else True
    except Exception:
        dialect = 'unknown'
        host = None
        port = None
        database = None
        user = None
        pw_ok = False

    return {
        'env_files_loaded': env_files,
        'backend_env_exists': BACKEND_ENV_FILE.exists(),
        'dialect': dialect,
        'host': host,
        'port': port,
        'database': database,
        'user': user,
        'password_configured': pw_ok,
        'pool_mode': 'sqlite' if dialect == 'sqlite' else ('nullpool' if cfg.use_null_pool else 'pooled'),
        'config_issues': issues,
        'configured': len(issues) == 0,
    }


@lru_cache
def get_settings() -> Settings:
    return Settings()
