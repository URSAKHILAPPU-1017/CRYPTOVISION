import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.endpoints.auth import router as auth_router
from app.api.v1.endpoints.intelligence import router as intelligence_router
from app.api.v1.endpoints.market import router as market_router
from app.api.v1.endpoints.notifications import router as notifications_router
from app.api.v1.endpoints.portfolios import router as portfolios_router
from app.api.v1.endpoints.system import (
    database_health_handler,
    health_handler,
    router as system_router,
    version_health_handler,
)
from app.api.v1.endpoints.users import router as users_router
from app.core.config import get_email_config_diagnostics, get_settings
from app.core.database import Base, engine
from app.core.logging_config import configure_logging, get_logger
import app.models  # noqa: F401
from app.workers.alert_worker import alert_worker_loop

settings = get_settings()
configure_logging()
startup_logger = get_logger('startup')


@asynccontextmanager
async def lifespan(_app: FastAPI):
    diag = get_email_config_diagnostics(settings)
    if diag['configured']:
        startup_logger.info('%s', diag['message'])
    else:
        startup_logger.warning('%s', diag['message'])

    stop_event = asyncio.Event()
    worker_task: asyncio.Task | None = None
    if settings.enable_background_alert_worker and not settings.is_serverless:
        worker_task = asyncio.create_task(alert_worker_loop(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.app_name,
    version='1.0.0',
    docs_url='/docs' if not settings.is_production else None,
    redoc_url='/redoc' if not settings.is_production else None,
    lifespan=lifespan,
)

if settings.environment == 'development' and not settings.db_config_issues and settings.is_sqlite:
    Base.metadata.create_all(bind=engine)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'OPTIONS'],
    allow_headers=['Authorization', 'Content-Type', 'X-CSRF-Token', 'X-Auth-Mode'],
)


@app.middleware('http')
async def security_headers_middleware(request: Request, call_next) -> Response:
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'
    if settings.is_production:
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response


app.include_router(system_router, prefix=settings.api_prefix)
app.include_router(auth_router, prefix=settings.api_prefix)
app.include_router(users_router, prefix=settings.api_prefix)
app.include_router(market_router, prefix=settings.api_prefix)
app.include_router(portfolios_router, prefix=settings.api_prefix)
app.include_router(notifications_router, prefix=settings.api_prefix)
app.include_router(intelligence_router, prefix=settings.api_prefix)


app.add_api_route('/api/health', health_handler, methods=['GET'], tags=['System'])
app.add_api_route('/api/health/database', database_health_handler, methods=['GET'], tags=['System'])
app.add_api_route('/api/health/version', version_health_handler, methods=['GET'], tags=['System'])


@app.get('/', include_in_schema=False)
def root() -> dict[str, str]:
    return {'service': settings.app_name, 'status': 'online'}
