from collections.abc import Generator
import re
from typing import Any

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_database_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith('postgres://'):
        url = 'postgresql+psycopg://' + url[len('postgres://'):]
    elif url.startswith('postgresql://'):
        url = 'postgresql+psycopg://' + url[len('postgresql://'):]
    return url


def _sanitize_db_error(exc: Exception) -> str:
    msg = re.sub(r'([a-zA-Z0-9+_-]+://[^:\s]+:)[^@\s]+(@)', r'\1***\2', str(exc))
    settings = get_settings()
    try:
        pw = settings.sqlalchemy_url.password
        if pw:
            msg = msg.replace(pw, '***')
    except Exception:
        pass
    return f'{type(exc).__name__}: {msg.strip()[:300]}'


def build_engine(raw_url: str | URL | None = None):
    settings = get_settings()
    if isinstance(raw_url, URL):
        db_url = raw_url
    elif isinstance(raw_url, str) and raw_url.strip():
        db_url = make_url(normalize_database_url(raw_url))
    else:
        db_url = settings.sqlalchemy_url

    is_sqlite = db_url.get_backend_name() == 'sqlite'
    connect_args: dict[str, Any] = {}
    engine_kwargs: dict[str, Any] = {'pool_pre_ping': True}

    if is_sqlite:
        connect_args['check_same_thread'] = False
    else:
        host = (db_url.host or '').lower()
        connect_args['connect_timeout'] = settings.db_connect_timeout
        if settings.db_ssl_mode and 'sslmode' not in db_url.query:
            connect_args['sslmode'] = settings.db_ssl_mode
        elif 'sslmode' not in db_url.query and host not in {'localhost', '127.0.0.1'}:
            # Managed PostgreSQL (e.g. Neon) requires TLS/SSL
            connect_args['sslmode'] = 'require'

        if settings.use_null_pool:
            engine_kwargs['poolclass'] = NullPool
        else:
            engine_kwargs.update({
                'pool_size': settings.db_pool_size,
                'max_overflow': settings.db_max_overflow,
                'pool_timeout': settings.db_pool_timeout,
                'pool_recycle': settings.db_pool_recycle,
                'pool_use_lifo': True,
            })

    return create_engine(db_url, connect_args=connect_args, **engine_kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def _detect_client_ssl(db: Session) -> bool | str:
    try:
        sa_conn = db.connection()
        raw_conn = getattr(sa_conn, 'connection', None)
        drv_conn = getattr(raw_conn, 'driver_connection', raw_conn)
        pgconn = getattr(drv_conn, 'pgconn', None)
        if pgconn is not None and hasattr(pgconn, 'ssl_in_use'):
            return bool(pgconn.ssl_in_use)
    except Exception:
        pass
    try:
        ssl_val = db.execute(text('SELECT ssl FROM pg_stat_ssl WHERE pid = pg_backend_pid()')).scalar()
        if ssl_val is not None:
            return bool(ssl_val)
    except Exception:
        db.rollback()
    return 'require (client enforced)'


def get_database_status(db: Session) -> dict[str, Any]:
    settings = get_settings()
    try:
        url = db.bind.url if db.bind else settings.sqlalchemy_url
        dialect = db.bind.dialect.name if db.bind else url.get_backend_name()
        host = url.host or ('local-sqlite' if dialect == 'sqlite' else None)
        port = url.port
        default_db = url.database if dialect != 'sqlite' else 'sqlite'
    except Exception:
        dialect = 'unknown'
        host = None
        port = None
        default_db = None

    issues = settings.db_config_issues
    db_ok = False
    alembic_rev = 'untracked'
    postgres_version: str | None = None
    current_database: str | None = default_db
    current_user: str | None = None
    ssl_active: bool | str = False
    tables_count = 0
    error_message: str | None = None

    if issues:
        error_message = (
            f"Database configuration incomplete: {', '.join(issues)}. "
            'Set DATABASE_URL to your PostgreSQL connection string (or sqlite:///./crypto_vision.db for local dev).'
        )
    else:
        try:
            db.execute(text('SELECT 1'))
            db_ok = True
            if dialect == 'postgresql':
                postgres_version = str(db.execute(text('SELECT version()')).scalar() or '')
                current_database = str(db.execute(text('SELECT current_database()')).scalar() or default_db or '')
                current_user = str(db.execute(text('SELECT current_user')).scalar() or '')
                tables_count = int(
                    db.execute(
                        text(
                            "SELECT COUNT(*) FROM information_schema.tables "
                            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
                        )
                    ).scalar()
                    or 0
                )
                ssl_active = _detect_client_ssl(db)
            elif db.bind:
                tables_count = len(inspect(db.bind).get_table_names())

            if db.bind and inspect(db.bind).has_table('alembic_version'):
                row = db.execute(text('SELECT version_num FROM alembic_version LIMIT 1')).first()
                if row and row[0]:
                    alembic_rev = str(row[0])
        except Exception as exc:
            db.rollback()
            db_ok = False
            error_message = _sanitize_db_error(exc)

    return {
        'database': 'ok' if db_ok else 'error',
        'connected': db_ok,
        'dialect': dialect,
        'pool_mode': 'sqlite' if dialect == 'sqlite' else ('nullpool' if settings.use_null_pool else 'pooled'),
        'host': host,
        'port': port,
        'current_database': current_database,
        'current_user': current_user,
        'postgres_version': postgres_version,
        'ssl_active': ssl_active,
        'tables_count': tables_count,
        'postgres_connected': bool(db_ok and dialect == 'postgresql'),
        'alembic_revision': alembic_rev,
        'error': error_message,
    }
