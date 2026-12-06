from decimal import Decimal

import pytest

from app.domain.accounting import (
    FifoLot,
    Transaction,
    TransactionType,
    apply_transaction,
    calculate_fifo,
    calculate_portfolio_positions,
)


def test_buy_includes_fee_in_unit_cost() -> None:
    lots, realized = apply_transaction([], Transaction('btc', TransactionType.BUY, Decimal('2'), Decimal('100'), Decimal('4')))
    assert realized == Decimal('0')
    assert lots == [FifoLot(Decimal('2'), Decimal('102'))]


def test_partial_fifo_sale_realizes_profit_and_preserves_residual_lot() -> None:
    transactions = [
        Transaction('btc', TransactionType.BUY, Decimal('1'), Decimal('100'), occurred_at=None),
        Transaction('btc', TransactionType.BUY, Decimal('2'), Decimal('150'), occurred_at=None),
        Transaction('btc', TransactionType.SELL, Decimal('1.5'), Decimal('200'), Decimal('1'), occurred_at=None),
    ]
    lots, realized = calculate_fifo(transactions)
    assert realized == Decimal('124')
    assert lots == [FifoLot(Decimal('1.5'), Decimal('150'))]


def test_sell_cannot_create_negative_holdings() -> None:
    with pytest.raises(ValueError, match='exceeds available'):
        apply_transaction([], Transaction('eth', TransactionType.SELL, Decimal('1'), Decimal('100')))


def test_transfer_in_and_out_adjusts_lots_without_realizing_pnl() -> None:
    positions = calculate_portfolio_positions([
        Transaction('bitcoin', TransactionType.TRANSFER_IN, Decimal('1.5'), Decimal('50000'), Decimal('10')),
        Transaction('bitcoin', TransactionType.TRANSFER_OUT, Decimal('0.5'), Decimal('60000'), Decimal('5')),
    ])
    btc = positions['bitcoin']
    assert btc.quantity == Decimal('1.0')
    assert btc.realized_pnl == Decimal('0')
    assert btc.cost_basis > Decimal('50000')
