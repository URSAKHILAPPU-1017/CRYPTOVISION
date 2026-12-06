"""Verify Crypto Vision PostgreSQL / Neon database connection via SQLAlchemy DATABASE_URL.

Usage (from backend/):
    .\.venv\Scripts\python.exe scripts\check_db.py
"""
from pathlib import Path
import sys

from sqlalchemy import inspect, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import BACKEND_ENV_FILE, get_database_config_diagnostics, get_settings
from app.core.database import Base, SessionLocal, _sanitize_db_error, build_engine
import app.models  # noqa: F401


def main() -> int:
    print('--- Crypto Vision PostgreSQL Connectivity Diagnostic ---')
    settings = get_settings()
    diag = get_database_config_diagnostics(settings)

    if BACKEND_ENV_FILE.exists():
        print(f'[PASS] Environment file detected: {BACKEND_ENV_FILE.name} (loaded={diag["env_files_loaded"]})')
    else:
        print(f'[INFO] backend/.env not found; checking process environment variables ({diag["env_files_loaded"]})')

    print(
        f'Target configuration: dialect={diag["dialect"]} pool_mode={diag["pool_mode"]} '
        f'host={diag["host"]} port={diag["port"]} db={diag["database"]}'
    )

    if not diag['configured']:
        issues = ', '.join(diag['config_issues'])  # type: ignore[arg-type]
        print(f'[BLOCKED] Missing or invalid DATABASE_URL configuration: {issues}')
        print('Action: Set DATABASE_URL in backend/.env (PostgreSQL/Neon URI for cloud, or sqlite:///./crypto_vision.db for local dev).')
        print('DATABASE STATUS: NOT CONNECTED (BLOCKED)')
        return 2

    if diag['dialect'] == 'sqlite':
        print('[INFO] DATABASE_URL resolves to local SQLite development database (cloud PostgreSQL not configured).')

    check_engine = None
    try:
        check_engine = build_engine()
        with check_engine.connect() as conn:
            print(f'[PASS] Database connection established ({diag["dialect"]})')

            if diag['dialect'] == 'postgresql':
                raw_conn = getattr(conn, 'connection', None)
                drv_conn = getattr(raw_conn, 'driver_connection', raw_conn)
                pgconn = getattr(drv_conn, 'pgconn', None)
                client_ssl = getattr(pgconn, 'ssl_in_use', None)
                if client_ssl is True:
                    print('[PASS] Client-to-PostgreSQL TLS/SSL encryption confirmed active (libpq ssl_in_use = True)')
                elif client_ssl is False:
                    print('[FAIL] Client-to-PostgreSQL socket is unencrypted (libpq ssl_in_use = False)')
                    return 1
                else:
                    print(f'[PASS] SSL/TLS configured (sslmode={settings.db_ssl_mode or "require"})')

            one = conn.execute(text('SELECT 1')).scalar()
            if one != 1:
                print(f'[FAIL] SELECT 1 returned unexpected value: {one}')
                return 1
            print('[PASS] SELECT 1 returned 1')

            if diag['dialect'] == 'postgresql':
                pg_version = str(conn.execute(text('SELECT version()')).scalar() or 'unknown')
                curr_db = str(conn.execute(text('SELECT current_database()')).scalar() or 'unknown')
                curr_user = str(conn.execute(text('SELECT current_user')).scalar() or 'unknown')
                print(f'[PASS] PostgreSQL version: {pg_version.splitlines()[0]}')
                print(f'[PASS] Connected database: {curr_db} (user={curr_user})')
                present_tables = set(inspect(conn).get_table_names(schema='public'))
            else:
                present_tables = set(inspect(conn).get_table_names())

            expected_tables = set(Base.metadata.tables.keys())
            missing_tables = sorted(expected_tables - present_tables)
            alembic_rev = 'not applied'
            if 'alembic_version' in present_tables:
                row = conn.execute(text('SELECT version_num FROM alembic_version LIMIT 1')).first()
                if row and row[0]:
                    alembic_rev = str(row[0])

            print(f'[PASS] Application tables present: {len(present_tables)} (alembic_version={alembic_rev})')
            if missing_tables:
                print(f'[WARN] Missing expected ORM tables ({len(missing_tables)}): {missing_tables} — run alembic upgrade head')
            else:
                print(f'[PASS] All {len(expected_tables)} required ORM tables verified')

        db = SessionLocal()
        try:
            if db.execute(text('SELECT 1')).scalar() != 1:
                print('[FAIL] Application SessionLocal SELECT 1 failed')
                return 1
            print('[PASS] Application SessionLocal query succeeded')
        finally:
            db.close()

        check_engine.dispose()
        check_engine = None
        print('[PASS] Connection and engine pool closed cleanly')
        print('DATABASE STATUS: CONNECTED')
        return 0

    except Exception as exc:
        print(f'[FAIL] Database connection failed: {_sanitize_db_error(exc)}')
        print('DATABASE STATUS: NOT CONNECTED (FAILED)')
        return 1
    finally:
        if check_engine is not None:
            check_engine.dispose()


if __name__ == '__main__':
    sys.exit(main())
