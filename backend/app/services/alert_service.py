from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.fx import get_fx_rate
from app.integrations.market import fetch_market_snapshots
from app.models import AlertRule, Notification, Portfolio, User, UserPreference
from app.services.portfolio_service import build_portfolio_summary


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def evaluate_user_alerts(user: User, db: Session) -> list[Notification]:
    prefs = user.preferences or db.get(UserPreference, user.id)
    if prefs and not prefs.price_alerts:
        return []

    rules = db.scalars(
        select(AlertRule).where(AlertRule.user_id == user.id, AlertRule.is_enabled.is_(True))
    ).all()
    if not rules:
        return []

    asset_ids = [r.asset_id for r in rules if r.asset_id]
    feed = fetch_market_snapshots(db, coin_ids=asset_ids or ['bitcoin', 'ethereum'])
    snap_by_id = {item.asset_id: item for item in feed.items}

    default_portfolio = db.scalar(
        select(Portfolio).where(Portfolio.user_id == user.id).order_by(Portfolio.is_default.desc(), Portfolio.created_at.asc())
    )
    port_summary = build_portfolio_summary(default_portfolio, user, db) if default_portfolio else None

    now = datetime.now(timezone.utc)
    created: list[Notification] = []

    for rule in rules:
        if rule.last_triggered_at and (now - _as_utc(rule.last_triggered_at)) < timedelta(minutes=rule.cooldown_minutes):
            continue

        fx = get_fx_rate(rule.currency, db)
        fx_rate = fx.rate if fx.rate is not None else Decimal('1')
        threshold = Decimal(str(rule.threshold_value))
        triggered_title: str | None = None
        triggered_msg: str | None = None
        category = 'price'

        snap = snap_by_id.get(rule.asset_id) if rule.asset_id else None
        if rule.alert_type == 'price_above' and snap:
            cur_price = Decimal(str(snap.price_usd)) * fx_rate
            if cur_price >= threshold:
                triggered_title = f'{snap.symbol} crossed above {threshold:,.2f} {rule.currency}'
                triggered_msg = f'{snap.name} ({snap.symbol}) is trading at {cur_price:,.2f} {rule.currency}.'
        elif rule.alert_type == 'price_below' and snap:
            cur_price = Decimal(str(snap.price_usd)) * fx_rate
            if cur_price <= threshold:
                triggered_title = f'{snap.symbol} dropped below {threshold:,.2f} {rule.currency}'
                triggered_msg = f'{snap.name} ({snap.symbol}) is trading at {cur_price:,.2f} {rule.currency}.'
        elif rule.alert_type == 'pct_change_24h' and snap:
            if abs(snap.change_24h_pct) >= float(threshold):
                triggered_title = f'{snap.symbol} moved {snap.change_24h_pct:+.2f}% in 24h'
                triggered_msg = f'{snap.name} exceeded your ±{threshold}% 24-hour volatility threshold.'
                category = 'market'
        elif rule.alert_type == 'portfolio_value_above' and port_summary:
            val = Decimal(str(port_summary['total_value']))
            if val >= threshold:
                triggered_title = f'Portfolio reached {val:,.2f} {port_summary["currency"]}'
                triggered_msg = f'{port_summary["portfolio_name"]} exceeded your target of {threshold:,.2f} {rule.currency}.'
                category = 'portfolio'
        elif rule.alert_type == 'portfolio_value_below' and port_summary:
            val = Decimal(str(port_summary['total_value']))
            if val <= threshold:
                triggered_title = f'Portfolio fell below {threshold:,.2f} {rule.currency}'
                triggered_msg = f'{port_summary["portfolio_name"]} is valued at {val:,.2f} {port_summary["currency"]}.'
                category = 'portfolio'

        if triggered_title and triggered_msg:
            rule.last_triggered_at = now
            note = Notification(
                user_id=user.id,
                category=category,
                title=triggered_title,
                message=triggered_msg,
                metadata_json=json.dumps({'alert_id': rule.id, 'asset_id': rule.asset_id}),
                created_at=now,
            )
            db.add(note)
            created.append(note)

    if created:
        db.commit()
    return created
