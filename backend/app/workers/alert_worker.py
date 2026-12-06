import asyncio

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.logging_config import get_logger
from app.models import AlertRule, User
from app.services.alert_service import evaluate_user_alerts

logger = get_logger('alert_worker')


def evaluate_all_enabled_alerts(db: Session | None = None) -> int:
    triggered = 0
    owns_session = db is None
    session = db or SessionLocal()
    try:
        user_ids = session.scalars(
            select(AlertRule.user_id).where(AlertRule.is_enabled.is_(True)).distinct()
        ).all()
        for uid in user_ids:
            user = session.get(User, uid)
            if not user or not user.is_active:
                continue
            try:
                notes = evaluate_user_alerts(user, session)
                triggered += len(notes)
            except Exception as exc:
                logger.warning('Alert evaluation error for user %s: %s', uid, exc)
    finally:
        if owns_session:
            session.close()
    return triggered


async def alert_worker_loop(stop_event: asyncio.Event) -> None:
    settings = get_settings()
    interval = max(30, settings.alert_worker_interval_seconds)
    logger.info('Background alert worker started (interval=%ss)', interval)
    while not stop_event.is_set():
        try:
            count = await asyncio.to_thread(evaluate_all_enabled_alerts)
            if count:
                logger.info('Background alert worker triggered %d notification(s)', count)
        except Exception as exc:
            logger.exception('Unexpected alert worker loop error: %s', exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
    logger.info('Background alert worker stopped.')
