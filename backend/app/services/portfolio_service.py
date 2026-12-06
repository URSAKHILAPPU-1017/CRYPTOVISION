import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import io

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.accounting import Transaction, TransactionType, calculate_portfolio_positions
from app.integrations.fx import FxQuote, get_fx_rate
from app.integrations.market import DEFAULT_TRACKED_COINS, fetch_market_snapshots, fetch_price_history
from app.models import MarketSnapshot, Portfolio, PortfolioTransaction, User


def validate_portfolio_transactions(rows: list[PortfolioTransaction]) -> None:
    grouped: dict[str, list[Transaction]] = {}
    for row in rows:
        grouped.setdefault(row.asset_id, []).append(
            Transaction(
                asset_id=row.asset_id,
                transaction_type=TransactionType(row.transaction_type),
                quantity=Decimal(str(row.quantity)),
                unit_price=Decimal(str(row.unit_price_usd)),
                fee=Decimal(str(row.fee_usd)),
                occurred_at=row.occurred_at,
            )
        )
    calculate_portfolio_positions([tx for txs in grouped.values() for tx in txs])


def build_portfolio_summary(
    portfolio: Portfolio,
    user: User,
    db: Session,
    target_currency: str | None = None,
) -> dict:
    currency = (target_currency or user.currency or 'USD').upper()
    fx: FxQuote = get_fx_rate(currency, db)
    fx_rate = fx.rate if fx.rate is not None else Decimal('1')
    effective_currency = currency if fx.rate is not None else 'USD'

    tx_rows = db.scalars(
        select(PortfolioTransaction)
        .where(PortfolioTransaction.portfolio_id == portfolio.id, PortfolioTransaction.user_id == user.id)
        .order_by(PortfolioTransaction.occurred_at.asc())
    ).all()

    if not tx_rows:
        return {
            'portfolio_id': portfolio.id,
            'portfolio_name': portfolio.name,
            'is_empty': True,
            'currency': effective_currency,
            'fx_rate': float(fx_rate),
            'fx_status': fx.status,
            'fx_source': fx.source,
            'fx_updated_at': fx.fetched_at.isoformat() if fx.fetched_at else None,
            'market_status': 'live',
            'market_source': 'coingecko',
            'market_updated_at': None,
            'market_warning': None,
            'total_value': 0.0,
            'invested': 0.0,
            'unrealized_pnl': 0.0,
            'unrealized_pnl_pct': 0.0,
            'realized_pnl': 0.0,
            'today_pnl': 0.0,
            'today_pnl_pct': 0.0,
            'holdings': [],
            'recent_transactions': [],
        }

    meta_by_asset: dict[str, tuple[str, str]] = {}
    domain_txs: list[Transaction] = []
    for row in tx_rows:
        meta_by_asset[row.asset_id] = (row.asset_symbol, row.asset_name)
        domain_txs.append(
            Transaction(
                asset_id=row.asset_id,
                transaction_type=TransactionType(row.transaction_type),
                quantity=Decimal(str(row.quantity)),
                unit_price=Decimal(str(row.unit_price_usd)),
                fee=Decimal(str(row.fee_usd)),
                occurred_at=row.occurred_at,
            )
        )

    positions = calculate_portfolio_positions(domain_txs)
    active_asset_ids = [aid for aid, pos in positions.items() if pos.quantity > 0]
    feed = fetch_market_snapshots(db, coin_ids=list(set(active_asset_ids + ['bitcoin', 'ethereum'])))
    snap_by_id: dict[str, MarketSnapshot] = {item.asset_id: item for item in feed.items}

    total_value_usd = Decimal('0')
    total_cost_usd = Decimal('0')
    total_realized_usd = Decimal('0')
    total_today_pnl_usd = Decimal('0')

    holdings_raw: list[dict] = []
    for asset_id, pos in positions.items():
        total_realized_usd += pos.realized_pnl
        if pos.quantity <= 0:
            continue
        symbol, name = meta_by_asset.get(asset_id, (asset_id.upper(), asset_id.title()))
        snap = snap_by_id.get(asset_id)
        current_price_usd = Decimal(str(snap.price_usd)) if snap else None
        change_24h = float(snap.change_24h_pct) if snap else 0.0

        market_value_usd = (pos.quantity * current_price_usd) if current_price_usd is not None else None
        if market_value_usd is not None:
            total_value_usd += market_value_usd
            unrealized_usd = market_value_usd - pos.cost_basis
            unrealized_pct = float((unrealized_usd / pos.cost_basis) * 100) if pos.cost_basis > 0 else 0.0
            prev_price_factor = Decimal('1') + (Decimal(str(change_24h)) / Decimal('100'))
            if prev_price_factor > 0:
                prev_value_usd = market_value_usd / prev_price_factor
                total_today_pnl_usd += (market_value_usd - prev_value_usd)
        else:
            unrealized_usd = None
            unrealized_pct = None

        total_cost_usd += pos.cost_basis
        holdings_raw.append({
            'asset_id': asset_id,
            'symbol': snap.symbol if snap else symbol,
            'name': snap.name if snap else name,
            'image_url': snap.image_url if snap else None,
            'quantity': float(pos.quantity),
            'avg_buy_price': float(pos.avg_buy_price * fx_rate),
            'current_price': float(current_price_usd * fx_rate) if current_price_usd is not None else None,
            'current_price_usd': float(current_price_usd) if current_price_usd is not None else None,
            'change_24h_pct': change_24h,
            'cost_basis': float(pos.cost_basis * fx_rate),
            'cost_basis_usd': float(pos.cost_basis),
            'market_value': float(market_value_usd * fx_rate) if market_value_usd is not None else None,
            'market_value_usd': float(market_value_usd) if market_value_usd is not None else None,
            'unrealized_pnl': float(unrealized_usd * fx_rate) if unrealized_usd is not None else None,
            'unrealized_pnl_pct': round(unrealized_pct, 2) if unrealized_pct is not None else None,
            'realized_pnl': float(pos.realized_pnl * fx_rate),
            'allocation_pct': 0.0,
        })

    for item in holdings_raw:
        if total_value_usd > 0 and item['market_value_usd'] is not None:
            item['allocation_pct'] = round((item['market_value_usd'] / float(total_value_usd)) * 100.0, 2)

    holdings_raw.sort(key=lambda x: x['market_value_usd'] or 0.0, reverse=True)

    unrealized_total_usd = total_value_usd - total_cost_usd
    unrealized_total_pct = float((unrealized_total_usd / total_cost_usd) * 100) if total_cost_usd > 0 else 0.0
    prev_total_usd = total_value_usd - total_today_pnl_usd
    today_pct = float((total_today_pnl_usd / prev_total_usd) * 100) if prev_total_usd > 0 else 0.0

    recent_txs = [
        {
            'id': r.id,
            'asset_id': r.asset_id,
            'symbol': r.asset_symbol,
            'name': r.asset_name,
            'transaction_type': r.transaction_type,
            'quantity': float(r.quantity),
            'unit_price': float(Decimal(str(r.unit_price_usd)) * fx_rate),
            'fee': float(Decimal(str(r.fee_usd)) * fx_rate),
            'occurred_at': r.occurred_at.isoformat(),
            'exchange': r.exchange,
        }
        for r in reversed(tx_rows[-8:])
    ]

    return {
        'portfolio_id': portfolio.id,
        'portfolio_name': portfolio.name,
        'is_empty': len(holdings_raw) == 0 and len(tx_rows) == 0,
        'currency': effective_currency,
        'fx_rate': float(fx_rate),
        'fx_status': fx.status,
        'fx_source': fx.source,
        'fx_updated_at': fx.fetched_at.isoformat() if fx.fetched_at else None,
        'market_status': feed.status,
        'market_source': feed.source,
        'market_updated_at': feed.fetched_at.isoformat() if feed.fetched_at else None,
        'market_warning': feed.warning or fx.warning,
        'total_value': round(float(total_value_usd * fx_rate), 2),
        'invested': round(float(total_cost_usd * fx_rate), 2),
        'unrealized_pnl': round(float(unrealized_total_usd * fx_rate), 2),
        'unrealized_pnl_pct': round(unrealized_total_pct, 2),
        'realized_pnl': round(float(total_realized_usd * fx_rate), 2),
        'today_pnl': round(float(total_today_pnl_usd * fx_rate), 2),
        'today_pnl_pct': round(today_pct, 2),
        'holdings': holdings_raw,
        'recent_transactions': recent_txs,
    }


def build_portfolio_performance(
    portfolio: Portfolio,
    user: User,
    days: int,
    db: Session,
    target_currency: str | None = None,
) -> dict:
    currency = (target_currency or user.currency or 'USD').upper()
    fx = get_fx_rate(currency, db)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    effective_currency = currency if fx.rate is not None else 'USD'

    tx_rows = db.scalars(
        select(PortfolioTransaction)
        .where(PortfolioTransaction.portfolio_id == portfolio.id, PortfolioTransaction.user_id == user.id)
        .order_by(PortfolioTransaction.occurred_at.asc())
    ).all()

    if not tx_rows:
        return {
            'portfolio_id': portfolio.id,
            'currency': effective_currency,
            'days': days,
            'points': [],
            'source': 'coingecko',
            'status': 'empty',
        }

    asset_ids = sorted({row.asset_id for row in tx_rows})
    histories: dict[str, dict[str, float]] = {}
    all_dates: set[str] = set()
    for aid in asset_ids:
        res = fetch_price_history(aid, days, db)
        date_map = {pt.timestamp.strftime('%Y-%m-%d'): pt.price for pt in res.points}
        histories[aid] = date_map
        all_dates.update(date_map.keys())

    btc_hist = fetch_price_history('bitcoin', days, db)
    btc_map = {pt.timestamp.strftime('%Y-%m-%d'): pt.price for pt in btc_hist.points}

    if not all_dates:
        return {
            'portfolio_id': portfolio.id,
            'currency': effective_currency,
            'days': days,
            'points': [],
            'source': 'coingecko',
            'status': 'unavailable',
        }

    sorted_dates = sorted(all_dates)
    last_known_price: dict[str, float] = {}
    points: list[dict] = []
    first_portfolio_val: float | None = None
    first_btc_val: float | None = None

    for date_str in sorted_dates:
        day_end = datetime.strptime(date_str, '%Y-%m-%d').replace(tzinfo=timezone.utc) + timedelta(hours=23, minutes=59, seconds=59)
        day_txs = [
            Transaction(
                asset_id=r.asset_id,
                transaction_type=TransactionType(r.transaction_type),
                quantity=Decimal(str(r.quantity)),
                unit_price=Decimal(str(r.unit_price_usd)),
                fee=Decimal(str(r.fee_usd)),
                occurred_at=r.occurred_at,
            )
            for r in tx_rows
            if (r.occurred_at.replace(tzinfo=timezone.utc) if r.occurred_at.tzinfo is None else r.occurred_at) <= day_end
        ]
        if not day_txs:
            continue

        positions = calculate_portfolio_positions(day_txs)
        total_usd = 0.0
        invested_usd = 0.0
        for aid, pos in positions.items():
            if aid in histories and date_str in histories[aid]:
                last_known_price[aid] = histories[aid][date_str]
            price = last_known_price.get(aid) or float(pos.avg_buy_price)
            total_usd += float(pos.quantity) * price
            invested_usd += float(pos.cost_basis)

        if total_usd <= 0 and invested_usd <= 0:
            continue

        val_conv = round(total_usd * fx_rate, 2)
        inv_conv = round(invested_usd * fx_rate, 2)
        if first_portfolio_val is None and val_conv > 0:
            first_portfolio_val = val_conv
        btc_price = btc_map.get(date_str)
        if first_btc_val is None and btc_price:
            first_btc_val = btc_price

        benchmark = None
        if first_portfolio_val and first_btc_val and btc_price:
            benchmark = round(first_portfolio_val * (btc_price / first_btc_val), 2)

        points.append({
            'date': date_str,
            'label': datetime.strptime(date_str, '%Y-%m-%d').strftime('%b %d').upper(),
            'value': val_conv,
            'invested': inv_conv,
            'benchmark': benchmark,
        })

    return {
        'portfolio_id': portfolio.id,
        'currency': effective_currency,
        'days': days,
        'points': points,
        'source': 'coingecko + fifo_ledger',
        'status': 'live' if points else 'empty',
    }


def export_transactions_csv(rows: list[PortfolioTransaction]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['occurred_at', 'asset_id', 'symbol', 'name', 'transaction_type', 'quantity', 'unit_price_usd', 'fee_usd', 'exchange', 'notes'])
    for row in rows:
        writer.writerow([
            row.occurred_at.isoformat(),
            row.asset_id,
            row.asset_symbol,
            row.asset_name,
            row.transaction_type,
            str(row.quantity),
            str(row.unit_price_usd),
            str(row.fee_usd),
            row.exchange or '',
            row.notes or '',
        ])
    return output.getvalue()
