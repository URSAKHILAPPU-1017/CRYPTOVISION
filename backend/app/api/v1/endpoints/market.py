import json

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.countries import SUPPORTED_CURRENCIES
from app.core.database import get_db
from app.core.security import get_current_user
from app.integrations.fx import get_fx_rate, list_fx_rates
from app.integrations.market import (
    DEFAULT_TRACKED_COINS,
    compute_technical_indicators,
    fetch_market_snapshots,
    fetch_price_history,
)
from app.models import MarketSnapshot, User

router = APIRouter(prefix='/market', tags=['market'])


def _convert_coin(snap: MarketSnapshot, fx_rate: float) -> dict:
    try:
        spark = json.loads(snap.sparkline_json) if snap.sparkline_json else []
    except Exception:
        spark = []
    return {
        'asset_id': snap.asset_id,
        'symbol': snap.symbol,
        'name': snap.name,
        'image_url': snap.image_url,
        'price': round(float(snap.price_usd) * fx_rate, 6 if float(snap.price_usd) * fx_rate < 1 else 2),
        'price_usd': float(snap.price_usd),
        'change_24h_pct': round(float(snap.change_24h_pct), 2),
        'high_24h': round(float(snap.high_24h_usd) * fx_rate, 2) if snap.high_24h_usd is not None else None,
        'low_24h': round(float(snap.low_24h_usd) * fx_rate, 2) if snap.low_24h_usd is not None else None,
        'market_cap': round(float(snap.market_cap_usd) * fx_rate, 2) if snap.market_cap_usd is not None else None,
        'volume_24h': round(float(snap.volume_24h_usd) * fx_rate, 2) if snap.volume_24h_usd is not None else None,
        'circulating_supply': float(snap.circulating_supply) if snap.circulating_supply is not None else None,
        'total_supply': float(snap.total_supply) if snap.total_supply is not None else None,
        'market_cap_rank': snap.market_cap_rank,
        'sparkline': [round(float(p) * fx_rate, 4) for p in spark] if isinstance(spark, list) else [],
        'source': snap.source,
        'fetched_at': snap.fetched_at.isoformat(),
    }


@router.get('/currencies')
def get_supported_currencies(db: Session = Depends(get_db)) -> dict:
    rates = list_fx_rates(db)
    rate_map = {q.target_currency: q for q in rates}
    items = []
    for code, meta in SUPPORTED_CURRENCIES.items():
        q = rate_map.get(code)
        items.append({
            'code': code,
            'name': meta['name'],
            'symbol': meta['symbol'],
            'decimals': meta['decimals'],
            'rate_from_usd': float(q.rate) if q and q.rate is not None else None,
            'status': q.status if q else 'unavailable',
            'source': q.source if q else 'open.er-api.com',
            'fetched_at': q.fetched_at.isoformat() if q and q.fetched_at else None,
        })
    return {'base': 'USD', 'currencies': items}


@router.get('/overview')
def market_overview(
    currency: str = Query(default='USD', min_length=3, max_length=3),
    refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    fx = get_fx_rate(currency, db, force_refresh=refresh)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    effective_currency = currency.upper() if fx.rate is not None else 'USD'

    feed = fetch_market_snapshots(db, coin_ids=DEFAULT_TRACKED_COINS, force_refresh=refresh, per_page=30)
    coins = [_convert_coin(item, fx_rate) for item in feed.items]
    total_mcap = sum((c['market_cap'] or 0.0) for c in coins)
    total_vol = sum((c['volume_24h'] or 0.0) for c in coins)
    gainers = sorted(coins, key=lambda c: c['change_24h_pct'], reverse=True)[:5]
    losers = sorted(coins, key=lambda c: c['change_24h_pct'])[:5]
    btc = next((c for c in coins if c['asset_id'] == 'bitcoin'), None)
    eth = next((c for c in coins if c['asset_id'] == 'ethereum'), None)

    return {
        'currency': effective_currency,
        'fx_rate': fx_rate,
        'fx_status': fx.status,
        'fx_source': fx.source,
        'fx_updated_at': fx.fetched_at.isoformat() if fx.fetched_at else None,
        'status': feed.status,
        'source': feed.source,
        'updated_at': feed.fetched_at.isoformat() if feed.fetched_at else None,
        'warning': feed.warning or fx.warning,
        'total_market_cap': round(total_mcap, 2),
        'total_volume_24h': round(total_vol, 2),
        'btc': btc,
        'eth': eth,
        'trending': coins[:6],
        'gainers': gainers,
        'losers': losers,
        'coins': coins,
    }


@router.get('/coins')
def list_coins(
    q: str | None = Query(default=None, max_length=50),
    currency: str = Query(default='USD', min_length=3, max_length=3),
    refresh: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> dict:
    fx = get_fx_rate(currency, db)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    effective_currency = currency.upper() if fx.rate is not None else 'USD'

    feed = fetch_market_snapshots(db, force_refresh=refresh, per_page=50)
    coins = [_convert_coin(item, fx_rate) for item in feed.items]
    if q and q.strip():
        needle = q.strip().lower()
        coins = [c for c in coins if needle in c['name'].lower() or needle in c['symbol'].lower() or needle in c['asset_id'].lower()]
    return {
        'currency': effective_currency,
        'status': feed.status,
        'source': feed.source,
        'updated_at': feed.fetched_at.isoformat() if feed.fetched_at else None,
        'warning': feed.warning,
        'coins': coins,
    }


@router.get('/coins/{coin_id}')
def coin_detail(
    coin_id: str,
    currency: str = Query(default='USD', min_length=3, max_length=3),
    days: int = Query(default=90, ge=7, le=365),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    fx = get_fx_rate(currency or current_user.currency, db)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    effective_currency = (currency or current_user.currency).upper() if fx.rate is not None else 'USD'

    feed = fetch_market_snapshots(db, coin_ids=[coin_id])
    snap = next((item for item in feed.items if item.asset_id == coin_id), None)
    if not snap:
        raise HTTPException(status_code=404, detail=f'Cryptocurrency "{coin_id}" was not found from provider.')

    hist = fetch_price_history(coin_id, days=days, db=db)
    indicators = compute_technical_indicators(hist.points)

    return {
        'currency': effective_currency,
        'status': feed.status,
        'source': feed.source,
        'updated_at': feed.fetched_at.isoformat() if feed.fetched_at else None,
        'warning': feed.warning or hist.warning,
        'coin': _convert_coin(snap, fx_rate),
        'indicators': indicators,
        'history': [
            {
                'date': pt.timestamp.strftime('%Y-%m-%d'),
                'timestamp': pt.timestamp.isoformat(),
                'price': round(pt.price * fx_rate, 6 if pt.price * fx_rate < 1 else 2),
                'volume': round(pt.volume * fx_rate, 2) if pt.volume is not None else None,
            }
            for pt in hist.points
        ],
    }


@router.get('/history/{coin_id}')
def coin_history(
    coin_id: str,
    days: int = Query(default=30, ge=1, le=365),
    currency: str = Query(default='USD', min_length=3, max_length=3),
    db: Session = Depends(get_db),
) -> dict:
    fx = get_fx_rate(currency, db)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    effective_currency = currency.upper() if fx.rate is not None else 'USD'
    hist = fetch_price_history(coin_id, days=days, db=db)
    return {
        'asset_id': coin_id,
        'currency': effective_currency,
        'status': hist.status,
        'source': hist.source,
        'updated_at': hist.fetched_at.isoformat() if hist.fetched_at else None,
        'warning': hist.warning,
        'points': [
            {
                'timestamp': pt.timestamp.isoformat(),
                'label': pt.timestamp.strftime('%b %d').upper(),
                'price': round(pt.price * fx_rate, 6 if pt.price * fx_rate < 1 else 2),
            }
            for pt in hist.points
        ],
    }
