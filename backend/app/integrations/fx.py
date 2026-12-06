from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from threading import Lock

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.countries import SUPPORTED_CURRENCIES
from app.models import ExchangeRate

FX_TTL_MINUTES = 30
_fx_lock = Lock()


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@dataclass(frozen=True)
class FxQuote:
    base_currency: str
    target_currency: str
    rate: Decimal | None
    source: str
    fetched_at: datetime | None
    status: str  # 'live' | 'cached' | 'stale' | 'unavailable'
    warning: str | None = None


def get_fx_rate(target_currency: str, db: Session, force_refresh: bool = False) -> FxQuote:
    target = target_currency.upper().strip()
    if target == 'USD':
        return FxQuote(
            base_currency='USD',
            target_currency='USD',
            rate=Decimal('1'),
            source='identity',
            fetched_at=datetime.now(timezone.utc),
            status='live',
        )

    if target not in SUPPORTED_CURRENCIES:
        return FxQuote(
            base_currency='USD',
            target_currency=target,
            rate=None,
            source='unsupported',
            fetched_at=None,
            status='unavailable',
            warning=f'Currency {target} is not in the supported currency registry.',
        )

    now = datetime.now(timezone.utc)
    cached = db.get(ExchangeRate, ('USD', target))
    if cached and not force_refresh:
        age = now - _as_utc(cached.fetched_at)
        if age <= timedelta(minutes=FX_TTL_MINUTES):
            return FxQuote(
                base_currency='USD',
                target_currency=target,
                rate=Decimal(str(cached.rate)),
                source=cached.source,
                fetched_at=_as_utc(cached.fetched_at),
                status='cached',
            )

    settings = get_settings()
    with _fx_lock:
        # Re-check after lock
        cached = db.get(ExchangeRate, ('USD', target))
        if cached and not force_refresh and (datetime.now(timezone.utc) - _as_utc(cached.fetched_at)) <= timedelta(minutes=FX_TTL_MINUTES):
            return FxQuote(
                base_currency='USD',
                target_currency=target,
                rate=Decimal(str(cached.rate)),
                source=cached.source,
                fetched_at=_as_utc(cached.fetched_at),
                status='cached',
            )

        url = (
            f'https://v6.exchangerate-api.com/v6/{settings.exchange_rate_api_key}/latest/USD'
            if settings.exchange_rate_api_key
            else 'https://open.er-api.com/v6/latest/USD'
        )
        source_name = 'exchangerate-api' if settings.exchange_rate_api_key else 'open.er-api.com'

        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(url)
            resp.raise_for_status()
            payload = resp.json()
            rates = payload.get('conversion_rates') or payload.get('rates') or {}
            if not rates:
                raise ValueError('Exchange rate payload did not contain rate table.')

            fetched_at = datetime.now(timezone.utc)
            for code in SUPPORTED_CURRENCIES:
                if code == 'USD':
                    continue
                val = rates.get(code)
                if val is None:
                    continue
                rate_dec = Decimal(str(val))
                row = db.get(ExchangeRate, ('USD', code))
                if row is None:
                    db.add(ExchangeRate(base_currency='USD', target_currency=code, rate=rate_dec, source=source_name, fetched_at=fetched_at))
                else:
                    row.rate = rate_dec
                    row.source = source_name
                    row.fetched_at = fetched_at
            db.commit()

            refreshed = db.get(ExchangeRate, ('USD', target))
            if refreshed:
                return FxQuote(
                    base_currency='USD',
                    target_currency=target,
                    rate=Decimal(str(refreshed.rate)),
                    source=refreshed.source,
                    fetched_at=_as_utc(refreshed.fetched_at),
                    status='live',
                )
        except Exception as exc:
            db.rollback()
            if cached:
                return FxQuote(
                    base_currency='USD',
                    target_currency=target,
                    rate=Decimal(str(cached.rate)),
                    source=cached.source,
                    fetched_at=_as_utc(cached.fetched_at),
                    status='stale',
                    warning=f'FX provider unavailable ({exc}); displaying last known rate.',
                )
            return FxQuote(
                base_currency='USD',
                target_currency=target,
                rate=None,
                source=source_name,
                fetched_at=None,
                status='unavailable',
                warning=f'FX rate for {target} is currently unavailable.',
            )

    return FxQuote(
        base_currency='USD',
        target_currency=target,
        rate=None,
        source=source_name,
        fetched_at=None,
        status='unavailable',
        warning=f'Rate for {target} missing from provider response.',
    )


def list_fx_rates(db: Session, force_refresh: bool = False) -> list[FxQuote]:
    # Refresh once via EUR if needed so all currencies update in one batch
    get_fx_rate('EUR', db, force_refresh=force_refresh)
    rows = db.scalars(select(ExchangeRate).where(ExchangeRate.base_currency == 'USD')).all()
    by_code = {row.target_currency: row for row in rows}
    now = datetime.now(timezone.utc)
    result: list[FxQuote] = [
        FxQuote('USD', 'USD', Decimal('1'), 'identity', now, 'live'),
    ]
    for code in SUPPORTED_CURRENCIES:
        if code == 'USD':
            continue
        row = by_code.get(code)
        if row:
            age = now - _as_utc(row.fetched_at)
            status = 'cached' if age <= timedelta(minutes=FX_TTL_MINUTES) else 'stale'
            result.append(FxQuote('USD', code, Decimal(str(row.rate)), row.source, _as_utc(row.fetched_at), status))
        else:
            result.append(FxQuote('USD', code, None, 'open.er-api.com', None, 'unavailable', 'Rate not yet fetched.'))
    return result
