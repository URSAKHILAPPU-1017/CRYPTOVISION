from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum


class TransactionType(str, Enum):
    BUY = 'buy'
    SELL = 'sell'
    TRANSFER_IN = 'transfer_in'
    TRANSFER_OUT = 'transfer_out'


@dataclass(frozen=True)
class Transaction:
    asset_id: str
    transaction_type: TransactionType
    quantity: Decimal
    unit_price: Decimal
    fee: Decimal = Decimal('0')
    occurred_at: datetime | None = None


@dataclass(frozen=True)
class FifoLot:
    quantity: Decimal
    unit_cost: Decimal


@dataclass(frozen=True)
class AssetPosition:
    asset_id: str
    quantity: Decimal
    cost_basis: Decimal
    avg_buy_price: Decimal
    realized_pnl: Decimal


def _sort_key(tx: Transaction) -> datetime:
    if tx.occurred_at is None:
        return datetime.min.replace(tzinfo=timezone.utc)
    if tx.occurred_at.tzinfo is None:
        return tx.occurred_at.replace(tzinfo=timezone.utc)
    return tx.occurred_at.astimezone(timezone.utc)


def apply_transaction(lots: list[FifoLot], transaction: Transaction) -> tuple[list[FifoLot], Decimal]:
    if transaction.quantity <= 0:
        raise ValueError('Transaction quantity must be greater than zero.')
    if transaction.unit_price < 0 or transaction.fee < 0:
        raise ValueError('Price and fee cannot be negative.')

    if transaction.transaction_type in (TransactionType.BUY, TransactionType.TRANSFER_IN):
        unit_cost = transaction.unit_price + (transaction.fee / transaction.quantity)
        return [*lots, FifoLot(transaction.quantity, unit_cost)], Decimal('0')

    remaining = transaction.quantity
    is_sale = transaction.transaction_type is TransactionType.SELL
    realized = -(transaction.fee) if is_sale else Decimal('0')
    next_lots: list[FifoLot] = []
    for lot in lots:
        if remaining <= 0:
            next_lots.append(lot)
            continue
        consumed = min(lot.quantity, remaining)
        if is_sale:
            realized += consumed * (transaction.unit_price - lot.unit_cost)
        residual = lot.quantity - consumed
        if residual > 0:
            next_lots.append(FifoLot(residual, lot.unit_cost))
        remaining -= consumed

    if remaining > 0:
        raise ValueError('Sell quantity exceeds available holdings.')
    return next_lots, realized


def calculate_fifo(transactions: list[Transaction]) -> tuple[list[FifoLot], Decimal]:
    lots: list[FifoLot] = []
    realized = Decimal('0')
    for transaction in sorted(transactions, key=_sort_key):
        lots, transaction_realized = apply_transaction(lots, transaction)
        realized += transaction_realized
    return lots, realized


def calculate_portfolio_positions(transactions: list[Transaction]) -> dict[str, AssetPosition]:
    grouped: dict[str, list[Transaction]] = {}
    for tx in transactions:
        grouped.setdefault(tx.asset_id, []).append(tx)

    positions: dict[str, AssetPosition] = {}
    for asset_id, asset_txs in grouped.items():
        lots, realized = calculate_fifo(asset_txs)
        total_qty = sum((lot.quantity for lot in lots), Decimal('0'))
        total_cost = sum((lot.quantity * lot.unit_cost for lot in lots), Decimal('0'))
        avg_cost = (total_cost / total_qty) if total_qty > 0 else Decimal('0')
        positions[asset_id] = AssetPosition(
            asset_id=asset_id,
            quantity=total_qty,
            cost_basis=total_cost,
            avg_buy_price=avg_cost,
            realized_pnl=realized,
        )
    return positions
