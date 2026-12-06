from datetime import datetime, timezone
from decimal import Decimal
from secrets import compare_digest
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings, is_placeholder_secret
from app.core.database import get_db
from app.core.logging_config import get_logger
from app.core.security import get_current_user
from app.models import AlertRule, Notification, User
from app.services.alert_service import evaluate_user_alerts
from app.workers.alert_worker import evaluate_all_enabled_alerts

router = APIRouter(tags=['notifications'])
logger = get_logger('notifications')


class AlertCreateRequest(BaseModel):
    asset_id: str | None = Field(default=None, max_length=64)
    symbol: str | None = Field(default=None, max_length=16)
    alert_type: Literal['price_above', 'price_below', 'pct_change_24h', 'portfolio_value_above', 'portfolio_value_below']
    threshold_value: Decimal = Field(gt=0)
    currency: str = Field(default='USD', min_length=3, max_length=3)
    cooldown_minutes: int = Field(default=60, ge=5, le=1440)


class AlertToggleRequest(BaseModel):
    is_enabled: bool


@router.get('/notifications')
def list_notifications(
    evaluate: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if evaluate:
        try:
            evaluate_user_alerts(current_user, db)
        except Exception as exc:
            logger.warning('Alert evaluation failed for user %s: %s', current_user.id, exc)
    items = db.scalars(
        select(Notification)
        .where(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
    ).all()
    unread_count = sum(1 for item in items if not item.is_read)
    return {
        'unread_count': unread_count,
        'items': [
            {
                'id': item.id,
                'category': item.category,
                'title': item.title,
                'message': item.message,
                'is_read': item.is_read,
                'read_at': item.read_at.isoformat() if item.read_at else None,
                'created_at': item.created_at.isoformat(),
            }
            for item in items
        ],
    }


@router.post('/notifications/{notification_id}/read')
def mark_notification_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    item = db.get(Notification, notification_id)
    if not item or item.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Notification not found.')
    item.is_read = True
    item.read_at = datetime.now(timezone.utc)
    db.commit()
    return {'id': item.id, 'is_read': True}


@router.post('/notifications/read-all')
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    now = datetime.now(timezone.utc)
    items = db.scalars(
        select(Notification).where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
    ).all()
    for item in items:
        item.is_read = True
        item.read_at = now
    db.commit()
    return {'marked_read': len(items)}


@router.delete('/notifications/{notification_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    item = db.get(Notification, notification_id)
    if not item or item.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Notification not found.')
    db.delete(item)
    db.commit()


@router.get('/alerts')
def list_alerts(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(
        select(AlertRule).where(AlertRule.user_id == current_user.id).order_by(AlertRule.created_at.desc())
    ).all()
    return [
        {
            'id': r.id,
            'asset_id': r.asset_id,
            'symbol': r.symbol,
            'alert_type': r.alert_type,
            'threshold_value': float(r.threshold_value),
            'currency': r.currency,
            'is_enabled': r.is_enabled,
            'cooldown_minutes': r.cooldown_minutes,
            'last_triggered_at': r.last_triggered_at.isoformat() if r.last_triggered_at else None,
            'created_at': r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.post('/alerts', status_code=status.HTTP_201_CREATED)
def create_alert(
    payload: AlertCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.alert_type in ('price_above', 'price_below', 'pct_change_24h') and not payload.asset_id:
        raise HTTPException(status_code=422, detail='Asset is required for price or percentage movement alerts.')
    rule = AlertRule(
        user_id=current_user.id,
        asset_id=payload.asset_id.strip().lower() if payload.asset_id else None,
        symbol=(payload.symbol or payload.asset_id or '').upper()[:16] or None,
        alert_type=payload.alert_type,
        threshold_value=payload.threshold_value,
        currency=payload.currency.upper(),
        cooldown_minutes=payload.cooldown_minutes,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return {'id': rule.id, 'alert_type': rule.alert_type, 'threshold_value': float(rule.threshold_value)}


@router.patch('/alerts/{alert_id}')
def toggle_alert(
    alert_id: str,
    payload: AlertToggleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    rule = db.get(AlertRule, alert_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Alert rule not found.')
    rule.is_enabled = payload.is_enabled
    db.commit()
    return {'id': rule.id, 'is_enabled': rule.is_enabled}


@router.delete('/alerts/{alert_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_alert(
    alert_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    rule = db.get(AlertRule, alert_id)
    if not rule or rule.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Alert rule not found.')
    db.delete(rule)
    db.commit()


@router.post('/alerts/evaluate')
def run_alert_evaluation(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    created = evaluate_user_alerts(current_user, db)
    return {'triggered_count': len(created), 'titles': [n.title for n in created]}


@router.api_route('/cron/evaluate-alerts', methods=['GET', 'POST'])
def scheduled_alert_evaluation(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> dict:
    """Authenticated endpoint for Vercel Cron or external scheduler alert evaluation."""
    settings = get_settings()
    secret = (settings.cron_secret or '').strip()
    if is_placeholder_secret(secret):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail='CRON_SECRET is not configured on backend.',
        )
    token = ''
    if authorization and authorization.lower().startswith('bearer '):
        token = authorization[7:].strip()
    if not token or not compare_digest(token, secret):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid cron authorization.')
    triggered = evaluate_all_enabled_alerts(db=db)
    return {'status': 'ok', 'triggered_count': triggered}
