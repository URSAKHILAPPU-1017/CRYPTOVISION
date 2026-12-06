from datetime import datetime, timezone
import platform
import sys

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_email_config_diagnostics, get_settings
from app.core.database import get_database_status, get_db
from app.models import ExchangeRate, MarketSnapshot

router = APIRouter()
APP_VERSION = '1.0.0'


def health_handler(settings: Settings = Depends(get_settings), db: Session = Depends(get_db)) -> JSONResponse:
    db_info = get_database_status(db)
    email_diag = get_email_config_diagnostics(settings)
    market_cache = 'unavailable'
    fx_cache = 'unavailable'

    if db_info['connected']:
        try:
            snap_count = int(db.scalar(select(func.count()).select_from(MarketSnapshot)) or 0)
            fx_count = int(db.scalar(select(func.count()).select_from(ExchangeRate)) or 0)
            market_cache = f'warm ({snap_count} assets)' if snap_count > 0 else 'cold (awaiting first sync)'
            fx_cache = f'warm ({fx_count} pairs)' if fx_count > 0 else 'cold (awaiting first sync)'
        except Exception:
            db.rollback()

    overall = 'ok' if db_info['connected'] else 'degraded'
    return JSONResponse(
        status_code=status.HTTP_200_OK,
        content={
            'status': overall,
            'app_running': True,
            'service': settings.app_name,
            'version': APP_VERSION,
            'environment': settings.environment,
            'serverless': settings.is_serverless,
            'email_configured': email_diag['configured'],
            'email_provider': email_diag['provider'],
            'email_missing_variables': email_diag['missing_variables'],
            'sms_configured': settings.sms_configured,
            'market_cache_status': market_cache,
            'fx_cache_status': fx_cache,
            'coingecko_key_configured': bool(settings.coingecko_api_key),
            'llm_configured': bool(settings.llm_api_key),
            **db_info,
        },
    )


def database_health_handler(db: Session = Depends(get_db)) -> JSONResponse:
    db_info = get_database_status(db)
    connected = bool(db_info['connected'])
    code = status.HTTP_200_OK if connected else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=code,
        content={
            'status': 'connected' if connected else 'disconnected',
            **db_info,
        },
    )


def version_health_handler(settings: Settings = Depends(get_settings), db: Session = Depends(get_db)) -> dict[str, object]:
    db_info = get_database_status(db)
    return {
        'service': settings.app_name,
        'version': APP_VERSION,
        'environment': settings.environment,
        'python_version': f'{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}',
        'platform': platform.system(),
        'serverless': settings.is_serverless,
        'pool_mode': db_info['pool_mode'],
        'alembic_revision': db_info['alembic_revision'],
        'timestamp': datetime.now(timezone.utc).isoformat(),
    }


@router.get('/health')
def health(settings: Settings = Depends(get_settings), db: Session = Depends(get_db)) -> JSONResponse:
    return health_handler(settings, db)


@router.get('/health/database')
def health_database(db: Session = Depends(get_db)) -> JSONResponse:
    return database_health_handler(db)


@router.get('/health/version')
def health_version(settings: Settings = Depends(get_settings), db: Session = Depends(get_db)) -> dict[str, object]:
    return version_health_handler(settings, db)
