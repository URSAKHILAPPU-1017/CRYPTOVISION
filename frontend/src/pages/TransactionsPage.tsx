import { Edit3, Trash2, X } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { useAuth } from '../context/AuthContext'
import { deleteTransaction, extractErrorMessage, fetchTransactions, updateTransaction } from '../lib/api'
import { formatDateTime, formatMoney } from '../lib/format'
import type { TransactionRecord } from '../types'

export function TransactionsPage() {
  const { activePortfolioId, hideBalances } = useAuth()
  const [rows, setRows] = useState<TransactionRecord[]>([])
  const [typeFilter, setTypeFilter] = useState<string>('all')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [editing, setEditing] = useState<TransactionRecord | null>(null)
  const [editForm, setEditForm] = useState({
    transaction_type: 'buy' as TransactionRecord['transaction_type'],
    quantity: '',
    unit_price: '',
    fee: '0',
    exchange: '',
    notes: '',
  })

  const load = useCallback(() => {
    fetchTransactions(activePortfolioId || undefined)
      .then(setRows)
      .catch((err) => setError(extractErrorMessage(err, 'Unable to fetch transactions.')))
  }, [activePortfolioId])

  useEffect(() => {
    load()
  }, [load])

  function startEdit(tx: TransactionRecord) {
    setError('')
    setNotice('')
    setEditing(tx)
    setEditForm({
      transaction_type: tx.transaction_type,
      quantity: String(tx.quantity),
      unit_price: String(tx.original_unit_price ?? tx.unit_price_usd ?? 0),
      fee: String(tx.original_fee ?? tx.fee_usd ?? 0),
      exchange: tx.exchange || '',
      notes: tx.notes || '',
    })
  }

  async function saveEdit(e: FormEvent) {
    e.preventDefault()
    if (!editing) return
    setError('')
    try {
      await updateTransaction(editing.id, {
        transaction_type: editForm.transaction_type,
        quantity: editForm.quantity,
        unit_price: editForm.unit_price,
        fee: editForm.fee || '0',
        exchange: editForm.exchange,
        notes: editForm.notes,
      })
      setEditing(null)
      setNotice('Transaction updated and FIFO lots recalculated.')
      load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not update transaction.'))
    }
  }

  async function handleDelete(id: string) {
    setError('')
    setNotice('')
    try {
      await deleteTransaction(id)
      setNotice('Transaction deleted.')
      load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Cannot delete transaction.'))
    }
  }

  const filtered = rows.filter((r) => typeFilter === 'all' || r.transaction_type === typeFilter)

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="LEDGER / TRANSACTIONS"
        title="Transaction History"
        description="Audit trail of buys, sells, and transfers backing your FIFO cost basis. Original quote currency records are preserved."
        action={
          <select className="currency-select" value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
            <option value="all">All types</option>
            <option value="buy">Buy</option>
            <option value="sell">Sell</option>
            <option value="transfer_in">Transfer In</option>
            <option value="transfer_out">Transfer Out</option>
          </select>
        }
      />

      {error && <div className="form-alert error">{error}</div>}
      {notice && <div className="form-alert success">{notice}</div>}

      <section className="panel table-panel">
        {filtered.length === 0 ? (
          <div className="empty-state">
            <h4>No transactions recorded yet.</h4>
            <p>Record transactions from My Portfolio to populate your FIFO ledger.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Asset</th>
                  <th>Type</th>
                  <th>Quantity</th>
                  <th>Unit Price (Orig)</th>
                  <th>Fee (Orig)</th>
                  <th>Exchange</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((tx) => (
                  <tr key={tx.id}>
                    <td>{formatDateTime(tx.occurred_at)}</td>
                    <td><b>{tx.name}</b> <small>{tx.symbol}</small></td>
                    <td><span className={`source-badge ${tx.transaction_type === 'buy' ? 'success' : 'neutral'}`}>{tx.transaction_type.toUpperCase()}</span></td>
                    <td>{hideBalances ? '••••' : tx.quantity}</td>
                    <td>{formatMoney(tx.original_unit_price ?? tx.unit_price_usd ?? tx.unit_price, tx.quote_currency || 'USD', false, hideBalances)}</td>
                    <td>{formatMoney(tx.original_fee ?? tx.fee_usd ?? tx.fee, tx.quote_currency || 'USD', false, hideBalances)}</td>
                    <td>{tx.exchange || '—'}</td>
                    <td>
                      <div className="table-row-actions">
                        <button type="button" className="icon-button" aria-label="Edit transaction" onClick={() => startEdit(tx)}>
                          <Edit3 size={14} />
                        </button>
                        <button type="button" className="icon-button danger-icon" aria-label="Delete transaction" onClick={() => handleDelete(tx.id)}>
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {editing && (
        <div className="modal-backdrop" onClick={() => setEditing(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Edit {editing.symbol} Transaction</h3>
              <button type="button" className="icon-button" onClick={() => setEditing(null)}><X size={16} /></button>
            </div>
            <form onSubmit={saveEdit} className="modal-form">
              <div className="form-row">
                <label>
                  Type
                  <select value={editForm.transaction_type} onChange={(e) => setEditForm((f) => ({ ...f, transaction_type: e.target.value as any }))}>
                    <option value="buy">Buy</option>
                    <option value="sell">Sell</option>
                    <option value="transfer_in">Transfer In</option>
                    <option value="transfer_out">Transfer Out</option>
                  </select>
                </label>
                <label>
                  Quantity
                  <input required type="number" step="any" min="0.00000001" value={editForm.quantity} onChange={(e) => setEditForm((f) => ({ ...f, quantity: e.target.value }))} />
                </label>
              </div>
              <div className="form-row">
                <label>
                  Unit price ({editing.quote_currency || 'USD'})
                  <input required type="number" step="any" min="0" value={editForm.unit_price} onChange={(e) => setEditForm((f) => ({ ...f, unit_price: e.target.value }))} />
                </label>
                <label>
                  Fee ({editing.quote_currency || 'USD'})
                  <input type="number" step="any" min="0" value={editForm.fee} onChange={(e) => setEditForm((f) => ({ ...f, fee: e.target.value }))} />
                </label>
              </div>
              <label>Exchange / Source<input value={editForm.exchange} onChange={(e) => setEditForm((f) => ({ ...f, exchange: e.target.value }))} /></label>
              <label>Notes<input value={editForm.notes} onChange={(e) => setEditForm((f) => ({ ...f, notes: e.target.value }))} /></label>
              <button type="submit" className="button full-width">Save Changes</button>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
