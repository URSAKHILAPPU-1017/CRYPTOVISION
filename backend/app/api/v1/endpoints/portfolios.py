import csv
from datetime import datetime, timezone
from decimal import Decimal
import io
from typing import Literal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.integrations.fx import get_fx_rate
from app.integrations.market import fetch_market_snapshots
from app.models import Portfolio, PortfolioTransaction, User, Watchlist, WatchlistItem
from app.services.portfolio_service import (
    build_portfolio_performance,
    build_portfolio_summary,
    export_transactions_csv,
    validate_portfolio_transactions,
)

router = APIRouter(tags=['portfolios'])


class PortfolioCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=255)


class PortfolioUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=255)


class TransactionCreateRequest(BaseModel):
    portfolio_id: str
    asset_id: str = Field(min_length=1, max_length=64)
    asset_symbol: str | None = Field(default=None, max_length=16)
    asset_name: str | None = Field(default=None, max_length=120)
    transaction_type: Literal['buy', 'sell', 'transfer_in', 'transfer_out']
    quantity: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)
    fee: Decimal = Field(default=Decimal('0'), ge=0)
    quote_currency: str = Field(default='USD', min_length=3, max_length=3)
    occurred_at: datetime | None = None
    exchange: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=500)


class TransactionUpdateRequest(BaseModel):
    transaction_type: Literal['buy', 'sell', 'transfer_in', 'transfer_out'] | None = None
    quantity: Decimal | None = Field(default=None, gt=0)
    unit_price: Decimal | None = Field(default=None, ge=0)
    fee: Decimal | None = Field(default=None, ge=0)
    occurred_at: datetime | None = None
    exchange: str | None = Field(default=None, max_length=80)
    notes: str | None = Field(default=None, max_length=500)


class WatchlistItemRequest(BaseModel):
    asset_id: str = Field(min_length=1, max_length=64)
    symbol: str | None = Field(default=None, max_length=16)
    name: str | None = Field(default=None, max_length=120)


def _get_owned_portfolio(portfolio_id: str, user: User, db: Session) -> Portfolio:
    portfolio = db.get(Portfolio, portfolio_id)
    if not portfolio or portfolio.user_id != user.id:
        raise HTTPException(status_code=404, detail='Portfolio not found.')
    return portfolio


@router.get('/portfolios')
def list_portfolios(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    items = db.scalars(
        select(Portfolio)
        .where(Portfolio.user_id == current_user.id)
        .order_by(Portfolio.is_default.desc(), Portfolio.created_at.asc())
    ).all()
    return [
        {
            'id': p.id,
            'name': p.name,
            'description': p.description,
            'is_default': p.is_default,
            'created_at': p.created_at.isoformat(),
        }
        for p in items
    ]


@router.post('/portfolios', status_code=status.HTTP_201_CREATED)
def create_portfolio(
    payload: PortfolioCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    existing_count = db.scalars(select(Portfolio.id).where(Portfolio.user_id == current_user.id)).all()
    portfolio = Portfolio(
        user_id=current_user.id,
        name=payload.name.strip(),
        description=payload.description.strip() if payload.description else None,
        is_default=(len(existing_count) == 0),
    )
    db.add(portfolio)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='You already have a portfolio with this name.') from None
    db.refresh(portfolio)
    return {
        'id': portfolio.id,
        'name': portfolio.name,
        'description': portfolio.description,
        'is_default': portfolio.is_default,
        'created_at': portfolio.created_at.isoformat(),
    }


@router.put('/portfolios/{portfolio_id}')
def update_portfolio(
    portfolio_id: str,
    payload: PortfolioUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    portfolio = _get_owned_portfolio(portfolio_id, current_user, db)
    if payload.name is not None:
        portfolio.name = payload.name.strip()
    if payload.description is not None:
        portfolio.description = payload.description.strip() or None
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='You already have a portfolio with this name.') from None
    return {'id': portfolio.id, 'name': portfolio.name, 'description': portfolio.description, 'is_default': portfolio.is_default}


@router.delete('/portfolios/{portfolio_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_portfolio(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    portfolio = _get_owned_portfolio(portfolio_id, current_user, db)
    db.delete(portfolio)
    db.commit()


@router.get('/portfolios/{portfolio_id}/summary')
def portfolio_summary(
    portfolio_id: str,
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    portfolio = _get_owned_portfolio(portfolio_id, current_user, db)
    return build_portfolio_summary(portfolio, current_user, db, target_currency=currency)


@router.get('/portfolios/{portfolio_id}/performance')
def portfolio_performance(
    portfolio_id: str,
    days: int = Query(default=30, ge=7, le=365),
    currency: str | None = Query(default=None, min_length=3, max_length=3),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    portfolio = _get_owned_portfolio(portfolio_id, current_user, db)
    return build_portfolio_performance(portfolio, current_user, days, db, target_currency=currency)


@router.get('/transactions')
def list_transactions(
    portfolio_id: str | None = Query(default=None),
    asset_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    stmt = select(PortfolioTransaction).where(PortfolioTransaction.user_id == current_user.id)
    if portfolio_id:
        _get_owned_portfolio(portfolio_id, current_user, db)
        stmt = stmt.where(PortfolioTransaction.portfolio_id == portfolio_id)
    if asset_id:
        stmt = stmt.where(PortfolioTransaction.asset_id == asset_id)
    rows = db.scalars(stmt.order_by(PortfolioTransaction.occurred_at.desc())).all()
    return [
        {
            'id': r.id,
            'portfolio_id': r.portfolio_id,
            'asset_id': r.asset_id,
            'symbol': r.asset_symbol,
            'name': r.asset_name,
            'transaction_type': r.transaction_type,
            'quantity': float(r.quantity),
            'unit_price_usd': float(r.unit_price_usd),
            'fee_usd': float(r.fee_usd),
            'quote_currency': r.quote_currency,
            'original_unit_price': float(r.original_unit_price),
            'original_fee': float(r.original_fee),
            'occurred_at': r.occurred_at.isoformat(),
            'exchange': r.exchange,
            'notes': r.notes,
        }
        for r in rows
    ]


@router.post('/transactions', status_code=status.HTTP_201_CREATED)
def create_transaction(
    payload: TransactionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    portfolio = _get_owned_portfolio(payload.portfolio_id, current_user, db)

    quote_cur = payload.quote_currency.upper()
    fx = get_fx_rate(quote_cur, db)
    if fx.rate is None or fx.rate <= 0:
        raise HTTPException(status_code=503, detail=f'Exchange rate for {quote_cur} is unavailable.')
    fx_to_usd = Decimal('1') / fx.rate
    unit_price_usd = (payload.unit_price * fx_to_usd).quantize(Decimal('0.00000001'))
    fee_usd = (payload.fee * fx_to_usd).quantize(Decimal('0.00000001'))

    symbol = (payload.asset_symbol or payload.asset_id).upper()[:16]
    name = (payload.asset_name or payload.asset_id.replace('-', ' ').title())[:120]
    if not payload.asset_symbol or not payload.asset_name:
        feed = fetch_market_snapshots(db, coin_ids=[payload.asset_id])
        snap = next((s for s in feed.items if s.asset_id == payload.asset_id), None)
        if snap:
            symbol = snap.symbol
            name = snap.name

    row = PortfolioTransaction(
        portfolio_id=portfolio.id,
        user_id=current_user.id,
        asset_id=payload.asset_id.strip().lower(),
        asset_symbol=symbol,
        asset_name=name,
        transaction_type=payload.transaction_type,
        quantity=payload.quantity,
        unit_price_usd=unit_price_usd,
        fee_usd=fee_usd,
        quote_currency=quote_cur,
        original_unit_price=payload.unit_price,
        original_fee=payload.fee,
        fx_rate_to_usd=fx_to_usd.quantize(Decimal('0.00000001')),
        occurred_at=payload.occurred_at or datetime.now(timezone.utc),
        exchange=payload.exchange.strip() if payload.exchange else None,
        notes=payload.notes.strip() if payload.notes else None,
    )

    existing_rows = db.scalars(
        select(PortfolioTransaction).where(
            PortfolioTransaction.portfolio_id == portfolio.id,
            PortfolioTransaction.asset_id == row.asset_id,
        )
    ).all()
    try:
        validate_portfolio_transactions([*existing_rows, row])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None

    db.add(row)
    db.commit()
    db.refresh(row)
    return {'id': row.id, 'portfolio_id': row.portfolio_id, 'asset_id': row.asset_id, 'transaction_type': row.transaction_type}


@router.put('/transactions/{transaction_id}')
def update_transaction(
    transaction_id: str,
    payload: TransactionUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    row = db.get(PortfolioTransaction, transaction_id)
    if not row or row.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Transaction not found.')

    if payload.transaction_type is not None:
        row.transaction_type = payload.transaction_type
    if payload.quantity is not None:
        row.quantity = payload.quantity
    if payload.unit_price is not None:
        row.original_unit_price = payload.unit_price
        row.unit_price_usd = (payload.unit_price * Decimal(str(row.fx_rate_to_usd))).quantize(Decimal('0.00000001'))
    if payload.fee is not None:
        row.original_fee = payload.fee
        row.fee_usd = (payload.fee * Decimal(str(row.fx_rate_to_usd))).quantize(Decimal('0.00000001'))
    if payload.occurred_at is not None:
        row.occurred_at = payload.occurred_at
    if payload.exchange is not None:
        row.exchange = payload.exchange.strip() or None
    if payload.notes is not None:
        row.notes = payload.notes.strip() or None

    all_rows = db.scalars(
        select(PortfolioTransaction).where(
            PortfolioTransaction.portfolio_id == row.portfolio_id,
            PortfolioTransaction.asset_id == row.asset_id,
        )
    ).all()
    try:
        validate_portfolio_transactions(all_rows)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from None

    db.commit()
    return {'id': row.id, 'updated': True}


@router.delete('/transactions/{transaction_id}', status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    row = db.get(PortfolioTransaction, transaction_id)
    if not row or row.user_id != current_user.id:
        raise HTTPException(status_code=404, detail='Transaction not found.')
    remaining = db.scalars(
        select(PortfolioTransaction).where(
            PortfolioTransaction.portfolio_id == row.portfolio_id,
            PortfolioTransaction.asset_id == row.asset_id,
            PortfolioTransaction.id != row.id,
        )
    ).all()
    try:
        validate_portfolio_transactions(remaining)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f'Cannot delete this transaction because later sales depend on it: {exc}') from None
    db.delete(row)
    db.commit()


@router.get('/portfolios/{portfolio_id}/export-csv')
def export_portfolio_csv(
    portfolio_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    portfolio = _get_owned_portfolio(portfolio_id, current_user, db)
    rows = db.scalars(
        select(PortfolioTransaction)
        .where(PortfolioTransaction.portfolio_id == portfolio.id, PortfolioTransaction.user_id == current_user.id)
        .order_by(PortfolioTransaction.occurred_at.asc())
    ).all()
    csv_text = export_transactions_csv(rows)
    return Response(
        content=csv_text,
        media_type='text/csv',
        headers={'Content-Disposition': f'attachment; filename="{portfolio.name.lower().replace(" ", "_")}_transactions.csv"'},
    )


@router.post('/portfolios/{portfolio_id}/import-csv')
async def import_portfolio_csv(
    portfolio_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    portfolio = _get_owned_portfolio(portfolio_id, current_user, db)
    content = (await file.read()).decode('utf-8-sig', errors='replace')
    reader = csv.DictReader(io.StringIO(content))
    imported: list[PortfolioTransaction] = []
    for line in reader:
        asset_id = (line.get('asset_id') or '').strip().lower()
        tx_type = (line.get('transaction_type') or 'buy').strip().lower()
        if not asset_id or tx_type not in {'buy', 'sell', 'transfer_in', 'transfer_out'}:
            continue
        qty = Decimal(str(line.get('quantity') or '0'))
        price = Decimal(str(line.get('unit_price_usd') or '0'))
        fee = Decimal(str(line.get('fee_usd') or '0'))
        occ_raw = (line.get('occurred_at') or '').strip()
        occ = datetime.fromisoformat(occ_raw.replace('Z', '+00:00')) if occ_raw else datetime.now(timezone.utc)
        imported.append(
            PortfolioTransaction(
                portfolio_id=portfolio.id,
                user_id=current_user.id,
                asset_id=asset_id,
                asset_symbol=(line.get('symbol') or asset_id).upper()[:16],
                asset_name=(line.get('name') or asset_id.title())[:120],
                transaction_type=tx_type,
                quantity=qty,
                unit_price_usd=price,
                fee_usd=fee,
                quote_currency='USD',
                original_unit_price=price,
                original_fee=fee,
                fx_rate_to_usd=Decimal('1'),
                occurred_at=occ,
                exchange=(line.get('exchange') or '').strip()[:80] or None,
                notes=(line.get('notes') or '').strip()[:500] or None,
            )
        )
    if not imported:
        raise HTTPException(status_code=422, detail='No valid CSV rows found. Required columns: asset_id, transaction_type, quantity, unit_price_usd.')

    existing_rows = db.scalars(select(PortfolioTransaction).where(PortfolioTransaction.portfolio_id == portfolio.id)).all()
    try:
        validate_portfolio_transactions([*existing_rows, *imported])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=f'CSV validation failed: {exc}') from None

    db.add_all(imported)
    db.commit()
    return {'imported_count': len(imported)}


@router.get('/watchlists')
def get_watchlist(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    wl = db.scalar(select(Watchlist).where(Watchlist.user_id == current_user.id))
    if wl is None:
        wl = Watchlist(user_id=current_user.id, name='Primary Watchlist')
        db.add(wl)
        db.commit()
        db.refresh(wl)
    asset_ids = [item.asset_id for item in wl.items]
    snap_by_id = {}
    if asset_ids:
        feed = fetch_market_snapshots(db, coin_ids=asset_ids)
        snap_by_id = {s.asset_id: s for s in feed.items}
    fx = get_fx_rate(current_user.currency, db)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    return {
        'id': wl.id,
        'name': wl.name,
        'currency': current_user.currency if fx.rate is not None else 'USD',
        'items': [
            {
                'id': item.id,
                'asset_id': item.asset_id,
                'symbol': item.symbol,
                'name': item.name,
                'price': round(float(snap_by_id[item.asset_id].price_usd) * fx_rate, 2) if item.asset_id in snap_by_id else None,
                'change_24h_pct': round(snap_by_id[item.asset_id].change_24h_pct, 2) if item.asset_id in snap_by_id else None,
            }
            for item in wl.items
        ],
    }


@router.post('/watchlists/items', status_code=status.HTTP_201_CREATED)
def add_watchlist_item(
    payload: WatchlistItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    wl = db.scalar(select(Watchlist).where(Watchlist.user_id == current_user.id))
    if wl is None:
        wl = Watchlist(user_id=current_user.id, name='Primary Watchlist')
        db.add(wl)
        db.flush()

    aid = payload.asset_id.strip().lower()
    symbol = (payload.symbol or aid).upper()[:16]
    name = (payload.name or aid.replace('-', ' ').title())[:120]
    if not payload.symbol or not payload.name:
        feed = fetch_market_snapshots(db, coin_ids=[aid])
        snap = next((s for s in feed.items if s.asset_id == aid), None)
        if snap:
            symbol = snap.symbol
            name = snap.name

    item = WatchlistItem(watchlist_id=wl.id, asset_id=aid, symbol=symbol, name=name)
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail='Asset is already in your watchlist.') from None
    db.refresh(item)
    return {'id': item.id, 'asset_id': item.asset_id, 'symbol': item.symbol, 'name': item.name}


@router.delete('/watchlists/items/{asset_id}', status_code=status.HTTP_204_NO_CONTENT)
def remove_watchlist_item(
    asset_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    wl = db.scalar(select(Watchlist).where(Watchlist.user_id == current_user.id))
    if not wl:
        raise HTTPException(status_code=404, detail='Watchlist not found.')
    item = db.scalar(select(WatchlistItem).where(WatchlistItem.watchlist_id == wl.id, WatchlistItem.asset_id == asset_id))
    if not item:
        raise HTTPException(status_code=404, detail='Watchlist item not found.')
    db.delete(item)
    db.commit()
