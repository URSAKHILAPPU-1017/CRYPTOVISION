from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from threading import Lock
import time

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Asset, MarketSnapshot, PriceHistory

MARKET_CACHE_TTL_SECONDS = 45
HISTORY_CACHE_TTL_MINUTES = 15
_market_lock = Lock()
_history_lock = Lock()

DEFAULT_TRACKED_COINS = [
    'bitcoin', 'ethereum', 'tether', 'binancecoin', 'solana', 'ripple',
    'usd-coin', 'cardano', 'dogecoin', 'tron', 'avalanche-2', 'chainlink',
    'polkadot', 'polygon-ecosystem-token', 'litecoin', 'uniswap', 'near',
    'sui', 'aptos', 'arbitrum',
]


def _as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@dataclass(frozen=True)
class MarketFeedResult:
    items: list[MarketSnapshot]
    source: str
    status: str  # 'live' | 'cached' | 'stale' | 'unavailable'
    fetched_at: datetime | None
    warning: str | None = None


@dataclass(frozen=True)
class HistoryPoint:
    timestamp: datetime
    price: float
    volume: float | None = None
    market_cap: float | None = None


@dataclass(frozen=True)
class HistoryResult:
    asset_id: str
    points: list[HistoryPoint]
    source: str
    status: str
    fetched_at: datetime | None
    warning: str | None = None


class CoinGeckoClient:
    base_url = 'https://api.coingecko.com/api/v3'

    def __init__(self) -> None:
        self.settings = get_settings()

    def _headers(self) -> dict[str, str]:
        headers = {'Accept': 'application/json', 'User-Agent': 'CryptoVision/1.0'}
        if self.settings.coingecko_api_key:
            headers['x-cg-demo-api-key'] = self.settings.coingecko_api_key
        return headers

    def get_json(self, path: str, params: dict[str, object] | None = None) -> dict | list:
        url = f'{self.base_url}{path}'
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=12.0, headers=self._headers()) as client:
                    response = client.get(url, params=params)
                if response.status_code == 429:
                    retry_after = min(4.0, float(response.headers.get('Retry-After', 1.5 * (attempt + 1))))
                    if attempt < 2:
                        time.sleep(retry_after)
                        continue
                    raise RuntimeError('CoinGecko rate limit reached (HTTP 429).')
                response.raise_for_status()
                return response.json()
            except Exception as exc:
                last_exc = exc
                if attempt < 2:
                    time.sleep(0.8 * (attempt + 1))
        raise RuntimeError(str(last_exc or 'Market provider error'))


def fetch_market_snapshots(
    db: Session,
    coin_ids: list[str] | None = None,
    force_refresh: bool = False,
    per_page: int = 30,
) -> MarketFeedResult:
    now = datetime.now(timezone.utc)
    existing = db.scalars(
        select(MarketSnapshot).order_by(MarketSnapshot.market_cap_rank.asc().nulls_last())
    ).all()

    if existing and not force_refresh:
        newest = max(_as_utc(item.fetched_at) for item in existing)
        if (now - newest) <= timedelta(seconds=MARKET_CACHE_TTL_SECONDS):
            filtered = [item for item in existing if not coin_ids or item.asset_id in coin_ids]
            if not coin_ids or len(filtered) == len(set(coin_ids)):
                return MarketFeedResult(
                    items=filtered,
                    source='coingecko',
                    status='cached',
                    fetched_at=newest,
                )

    with _market_lock:
        # Re-check inside lock for request deduplication
        existing = db.scalars(
            select(MarketSnapshot).order_by(MarketSnapshot.market_cap_rank.asc().nulls_last())
        ).all()
        if existing and not force_refresh:
            newest = max(_as_utc(item.fetched_at) for item in existing)
            if (datetime.now(timezone.utc) - newest) <= timedelta(seconds=MARKET_CACHE_TTL_SECONDS):
                filtered = [item for item in existing if not coin_ids or item.asset_id in coin_ids]
                if not coin_ids or len(filtered) == len(set(coin_ids)):
                    return MarketFeedResult(items=filtered, source='coingecko', status='cached', fetched_at=newest)

        client = CoinGeckoClient()
        params: dict[str, object] = {
            'vs_currency': 'usd',
            'order': 'market_cap_desc',
            'per_page': per_page,
            'page': 1,
            'sparkline': 'true',
            'price_change_percentage': '24h',
        }
        if coin_ids:
            params['ids'] = ','.join(sorted(set(coin_ids)))

        try:
            payload = client.get_json('/coins/markets', params=params)
            if not isinstance(payload, list):
                raise ValueError('Unexpected response shape from CoinGecko /coins/markets')

            fetched_at = datetime.now(timezone.utc)
            updated_items: list[MarketSnapshot] = []
            for row in payload:
                cid = str(row['id'])
                symbol = str(row.get('symbol', '')).upper()
                name = str(row.get('name', cid))
                sparkline = row.get('sparkline_in_7d', {}).get('price') if isinstance(row.get('sparkline_in_7d'), dict) else None
                spark_json = json.dumps(sparkline[-24:] if isinstance(sparkline, list) else [])

                asset = db.get(Asset, cid)
                if asset is None:
                    db.add(
                        Asset(
                            id=cid,
                            symbol=symbol,
                            name=name,
                            coingecko_id=cid,
                            image_url=row.get('image'),
                            market_cap_rank=row.get('market_cap_rank'),
                            updated_at=fetched_at,
                        )
                    )
                else:
                    asset.symbol = symbol
                    asset.name = name
                    asset.image_url = row.get('image')
                    asset.market_cap_rank = row.get('market_cap_rank')
                    asset.updated_at = fetched_at

                snap = db.get(MarketSnapshot, cid)
                price_val = Decimal(str(row.get('current_price') or 0))
                if snap is None:
                    snap = MarketSnapshot(asset_id=cid, symbol=symbol, name=name, price_usd=price_val)
                    db.add(snap)

                snap.symbol = symbol
                snap.name = name
                snap.image_url = row.get('image')
                snap.price_usd = price_val
                snap.change_24h_pct = float(row.get('price_change_percentage_24h') or 0.0)
                snap.high_24h_usd = Decimal(str(row['high_24h'])) if row.get('high_24h') is not None else None
                snap.low_24h_usd = Decimal(str(row['low_24h'])) if row.get('low_24h') is not None else None
                snap.market_cap_usd = Decimal(str(row['market_cap'])) if row.get('market_cap') is not None else None
                snap.volume_24h_usd = Decimal(str(row['total_volume'])) if row.get('total_volume') is not None else None
                snap.circulating_supply = Decimal(str(row['circulating_supply'])) if row.get('circulating_supply') is not None else None
                snap.total_supply = Decimal(str(row['total_supply'])) if row.get('total_supply') is not None else None
                snap.market_cap_rank = row.get('market_cap_rank')
                snap.sparkline_json = spark_json
                snap.source = 'coingecko'
                snap.fetched_at = fetched_at
                updated_items.append(snap)

            db.commit()
            all_rows = db.scalars(
                select(MarketSnapshot).order_by(MarketSnapshot.market_cap_rank.asc().nulls_last())
            ).all()
            filtered = [item for item in all_rows if not coin_ids or item.asset_id in coin_ids]
            return MarketFeedResult(
                items=filtered,
                source='coingecko',
                status='live',
                fetched_at=fetched_at,
            )
        except Exception as exc:
            db.rollback()
            existing = db.scalars(
                select(MarketSnapshot).order_by(MarketSnapshot.market_cap_rank.asc().nulls_last())
            ).all()
            filtered = [item for item in existing if not coin_ids or item.asset_id in coin_ids]
            if filtered:
                newest = max(_as_utc(item.fetched_at) for item in filtered)
                return MarketFeedResult(
                    items=filtered,
                    source='coingecko (last cached)',
                    status='stale',
                    fetched_at=newest,
                    warning=f'Market provider refresh failed ({exc}). Showing last verified snapshot.',
                )
            return MarketFeedResult(
                items=[],
                source='coingecko',
                status='unavailable',
                fetched_at=None,
                warning=f'Market data temporarily unavailable ({exc}).',
            )


def fetch_price_history(
    asset_id: str,
    days: int,
    db: Session,
    force_refresh: bool = False,
) -> HistoryResult:
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    existing = db.scalars(
        select(PriceHistory)
        .where(PriceHistory.asset_id == asset_id, PriceHistory.vs_currency == 'usd', PriceHistory.timestamp >= cutoff)
        .order_by(PriceHistory.timestamp.asc())
    ).all()

    if existing and not force_refresh:
        newest = _as_utc(existing[-1].timestamp)
        span_days = (_as_utc(existing[-1].timestamp) - _as_utc(existing[0].timestamp)).total_seconds() / 86400
        if (now - newest) <= timedelta(hours=2 if days > 7 else 0.5) and span_days >= max(1, days - 3):
            return HistoryResult(
                asset_id=asset_id,
                points=[
                    HistoryPoint(
                        timestamp=_as_utc(r.timestamp),
                        price=float(r.price),
                        volume=float(r.volume) if r.volume is not None else None,
                        market_cap=float(r.market_cap) if r.market_cap is not None else None,
                    )
                    for r in existing
                ],
                source='coingecko',
                status='cached',
                fetched_at=newest,
            )

    with _history_lock:
        client = CoinGeckoClient()
        try:
            payload = client.get_json(
                f'/coins/{asset_id}/market_chart',
                params={'vs_currency': 'usd', 'days': days, 'interval': 'daily' if days >= 30 else None},
            )
            if not isinstance(payload, dict) or 'prices' not in payload:
                raise ValueError('Invalid market_chart payload')

            prices = payload.get('prices', [])
            volumes = {int(ts): float(val) for ts, val in payload.get('total_volumes', [])}
            mcaps = {int(ts): float(val) for ts, val in payload.get('market_caps', [])}

            # Upsert cleanly
            existing_map = {
                int(_as_utc(row.timestamp).timestamp() * 1000): row
                for row in db.scalars(
                    select(PriceHistory).where(PriceHistory.asset_id == asset_id, PriceHistory.vs_currency == 'usd')
                ).all()
            }
            points: list[HistoryPoint] = []
            for ts_ms, price_val in prices:
                ts_int = int(ts_ms)
                dt = datetime.fromtimestamp(ts_int / 1000.0, tz=timezone.utc)
                vol = volumes.get(ts_int)
                mc = mcaps.get(ts_int)
                points.append(HistoryPoint(timestamp=dt, price=float(price_val), volume=vol, market_cap=mc))
                if ts_int not in existing_map:
                    row = PriceHistory(
                        asset_id=asset_id,
                        vs_currency='usd',
                        timestamp=dt,
                        price=Decimal(str(price_val)),
                        volume=Decimal(str(vol)) if vol is not None else None,
                        market_cap=Decimal(str(mc)) if mc is not None else None,
                    )
                    db.add(row)
                    existing_map[ts_int] = row
            db.commit()
            return HistoryResult(
                asset_id=asset_id,
                points=points,
                source='coingecko',
                status='live',
                fetched_at=datetime.now(timezone.utc),
            )
        except Exception as exc:
            db.rollback()
            if existing:
                return HistoryResult(
                    asset_id=asset_id,
                    points=[
                        HistoryPoint(
                            timestamp=_as_utc(r.timestamp),
                            price=float(r.price),
                            volume=float(r.volume) if r.volume is not None else None,
                            market_cap=float(r.market_cap) if r.market_cap is not None else None,
                        )
                        for r in existing
                    ],
                    source='coingecko (last cached)',
                    status='stale',
                    fetched_at=_as_utc(existing[-1].timestamp),
                    warning=f'Historical data refresh failed ({exc}). Showing cached history.',
                )
            return HistoryResult(
                asset_id=asset_id,
                points=[],
                source='coingecko',
                status='unavailable',
                fetched_at=None,
                warning=f'Historical price data unavailable ({exc}).',
            )


def compute_technical_indicators(points: list[HistoryPoint]) -> dict[str, float | str | None]:
    if len(points) < 14:
        return {
            'sma_20': None,
            'sma_50': None,
            'ema_12': None,
            'ema_26': None,
            'rsi_14': None,
            'macd': None,
            'macd_signal': None,
            'volatility_30d_pct': None,
            'signal': 'insufficient_data',
        }
    import numpy as np
    import pandas as pd

    series = pd.Series([p.price for p in points], dtype='float64')
    sma_20 = float(series.rolling(20).mean().iloc[-1]) if len(series) >= 20 else None
    sma_50 = float(series.rolling(50).mean().iloc[-1]) if len(series) >= 50 else None
    ema_12 = series.ewm(span=12, adjust=False).mean()
    ema_26 = series.ewm(span=26, adjust=False).mean()
    macd_series = ema_12 - ema_26
    signal_series = macd_series.ewm(span=9, adjust=False).mean()

    delta = series.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi_series = 100 - (100 / (1 + rs))
    rsi_val = float(rsi_series.iloc[-1]) if not np.isnan(rsi_series.iloc[-1]) else None

    returns = series.pct_change().dropna()
    vol_30 = float(returns.tail(30).std() * np.sqrt(365) * 100) if len(returns) >= 5 else None

    macd_val = float(macd_series.iloc[-1])
    sig_val = float(signal_series.iloc[-1])
    signal_label = 'neutral'
    if rsi_val is not None:
        if rsi_val >= 70:
            signal_label = 'overbought'
        elif rsi_val <= 30:
            signal_label = 'oversold'
        elif macd_val > sig_val and (sma_20 is None or series.iloc[-1] > sma_20):
            signal_label = 'bullish'
        elif macd_val < sig_val and (sma_20 is None or series.iloc[-1] < sma_20):
            signal_label = 'bearish'

    return {
        'sma_20': round(sma_20, 4) if sma_20 is not None else None,
        'sma_50': round(sma_50, 4) if sma_50 is not None else None,
        'ema_12': round(float(ema_12.iloc[-1]), 4),
        'ema_26': round(float(ema_26.iloc[-1]), 4),
        'rsi_14': round(rsi_val, 2) if rsi_val is not None else None,
        'macd': round(macd_val, 4),
        'macd_signal': round(sig_val, 4),
        'volatility_30d_pct': round(vol_30, 2) if vol_30 is not None else None,
        'signal': signal_label,
    }
