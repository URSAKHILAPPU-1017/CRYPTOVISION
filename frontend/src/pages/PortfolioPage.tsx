import { Download, Edit3, Plus, Trash2, Upload, X } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { MetricCard, SourceBadge } from '../components/Analytics'
import { useAuth } from '../context/AuthContext'
import {
  api,
  createPortfolio,
  createTransaction,
  deletePortfolio,
  extractErrorMessage,
  fetchMarketCoins,
  fetchPortfolioSummary,
  renamePortfolio,
} from '../lib/api'
import { formatMoney, formatPercent } from '../lib/format'
import type { MarketCoin, PortfolioSummary } from '../types'

export function PortfolioPage() {
  const { currency, hideBalances, numberFormat, portfolios, activePortfolioId, setActivePortfolioId, refreshPortfolios } = useAuth()
  const compact = numberFormat === 'compact'

  const [summary, setSummary] = useState<PortfolioSummary | null>(null)
  const [coins, setCoins] = useState<MarketCoin[]>([])
  const [filterText, setFilterText] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const [portfolioModal, setPortfolioModal] = useState<'create' | 'rename' | null>(null)
  const [pName, setPName] = useState('')
  const [pDesc, setPDesc] = useState('')

  const [txModal, setTxModal] = useState(false)
  const [txForm, setTxForm] = useState({
    asset_id: 'bitcoin',
    transaction_type: 'buy' as 'buy' | 'sell' | 'transfer_in' | 'transfer_out',
    quantity: '',
    unit_price: '',
    fee: '0',
    quote_currency: currency,
    exchange: '',
    notes: '',
  })

  const load = useCallback(async () => {
    if (!activePortfolioId) {
      setSummary(null)
      return
    }
    try {
      const data = await fetchPortfolioSummary(activePortfolioId, currency)
      setSummary(data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to load portfolio.'))
    }
  }, [activePortfolioId, currency])

  useEffect(() => {
    load()
  }, [load])

  useEffect(() => {
    fetchMarketCoins(undefined, currency)
      .then((res) => setCoins(res.coins || []))
      .catch(() => {})
  }, [currency])

  async function handlePortfolioSubmit(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      if (portfolioModal === 'create') {
        const created = await createPortfolio(pName, pDesc)
        await refreshPortfolios()
        setActivePortfolioId(created.id)
        setNotice(`Created portfolio "${created.name}".`)
      } else if (portfolioModal === 'rename' && activePortfolioId) {
        await renamePortfolio(activePortfolioId, pName, pDesc)
        await refreshPortfolios()
        setNotice('Portfolio updated.')
      }
      setPortfolioModal(null)
      setPName('')
      setPDesc('')
    } catch (err) {
      setError(extractErrorMessage(err, 'Portfolio operation failed.'))
    }
  }

  async function handleDeletePortfolio() {
    if (!activePortfolioId) return
    if (!window.confirm('Delete this portfolio and all its transactions? This cannot be undone.')) return
    try {
      await deletePortfolio(activePortfolioId)
      const remaining = await refreshPortfolios()
      setActivePortfolioId(remaining[0]?.id ?? null)
      setNotice('Portfolio deleted.')
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not delete portfolio.'))
    }
  }

  async function handleAddTx(e: FormEvent) {
    e.preventDefault()
    if (!activePortfolioId) return
    setError('')
    const selectedCoin = coins.find((c) => c.asset_id === txForm.asset_id)
    try {
      await createTransaction({
        portfolio_id: activePortfolioId,
        asset_id: txForm.asset_id,
        asset_symbol: selectedCoin?.symbol,
        asset_name: selectedCoin?.name,
        transaction_type: txForm.transaction_type,
        quantity: txForm.quantity,
        unit_price: txForm.unit_price,
        fee: txForm.fee || '0',
        quote_currency: txForm.quote_currency,
        exchange: txForm.exchange || undefined,
        notes: txForm.notes || undefined,
      })
      setTxModal(false)
      setTxForm((c) => ({ ...c, quantity: '', unit_price: '', fee: '0', notes: '' }))
      setNotice('Transaction recorded and FIFO cost basis updated.')
      await load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not record transaction.'))
    }
  }

  async function handleExportCsv() {
    if (!activePortfolioId) return
    const res = await api.get(`/portfolios/${activePortfolioId}/export-csv`, { responseType: 'blob' })
    const url = URL.createObjectURL(res.data)
    const a = document.createElement('a')
    a.href = url
    a.download = `${(summary?.portfolio_name || 'portfolio').toLowerCase().replace(/\s+/g, '_')}_transactions.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  async function handleImportCsv(file: File | null) {
    if (!file || !activePortfolioId) return
    setError('')
    const form = new FormData()
    form.append('file', file)
    try {
      const { data } = await api.post(`/portfolios/${activePortfolioId}/import-csv`, form)
      setNotice(`Imported ${data.imported_count} transaction(s) from CSV.`)
      await load()
    } catch (err) {
      setError(extractErrorMessage(err, 'CSV import failed.'))
    }
  }

  const filteredHoldings = (summary?.holdings || []).filter(
    (h) => !filterText || h.name.toLowerCase().includes(filterText.toLowerCase()) || h.symbol.toLowerCase().includes(filterText.toLowerCase()),
  )

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="PORTFOLIO / FIFO LEDGER"
        title={summary?.portfolio_name || 'My Portfolios'}
        description="Transactions are the single source of truth. Cost basis and P&L are calculated using FIFO lots in Python."
        action={
          <div className="header-actions-row">
            <button type="button" className="button button-quiet button-small" onClick={() => { setPName(''); setPDesc(''); setPortfolioModal('create') }}>
              <Plus size={14} /> New Portfolio
            </button>
            {activePortfolioId && (
              <>
                <button
                  type="button"
                  className="button button-quiet button-small"
                  onClick={() => {
                    const cur = portfolios.find((p) => p.id === activePortfolioId)
                    setPName(cur?.name || '')
                    setPDesc(cur?.description || '')
                    setPortfolioModal('rename')
                  }}
                >
                  <Edit3 size={14} /> Rename
                </button>
                <button type="button" className="button button-small" onClick={() => {
                  const btc = coins.find((c) => c.asset_id === txForm.asset_id)
                  setTxForm((c) => ({ ...c, quote_currency: currency, unit_price: btc ? String(btc.price) : c.unit_price }))
                  setTxModal(true)
                }}>
                  <Plus size={14} /> Record Transaction
                </button>
              </>
            )}
          </div>
        }
      />

      {error && <div className="form-alert error">{error}</div>}
      {notice && <div className="form-alert success">{notice}</div>}

      {portfolios.length > 0 && (
        <div className="portfolio-tabs">
          {portfolios.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`portfolio-tab ${p.id === activePortfolioId ? 'active' : ''}`}
              onClick={() => setActivePortfolioId(p.id)}
            >
              {p.name}
            </button>
          ))}
        </div>
      )}

      {!activePortfolioId ? (
        <section className="panel empty-hero-panel">
          <h2>Create a portfolio to get started.</h2>
          <p>Organize long-term holdings, active trades, or watch strategies in isolated FIFO portfolios.</p>
          <button type="button" className="button" onClick={() => setPortfolioModal('create')}>Create Your First Portfolio</button>
        </section>
      ) : (
        <>
          <div className="metrics-grid compact-metrics">
            <MetricCard label={`Total Value (${currency})`} value={formatMoney(summary?.total_value, currency, compact, hideBalances)} delta={summary?.today_pnl_pct} detail="today" />
            <MetricCard label="Cost Basis (FIFO)" value={formatMoney(summary?.invested, currency, compact, hideBalances)} detail="Fee-adjusted lots" accent="blue" />
            <MetricCard label="Realized P&L" value={formatMoney(summary?.realized_pnl, currency, compact, hideBalances)} delta={summary?.unrealized_pnl_pct} detail="Unrealized % return" accent="green" />
          </div>

          <section className="panel table-panel">
            <div className="panel-header">
              <div>
                <span className="eyebrow">ACTIVE HOLDINGS / {filteredHoldings.length}</span>
                <h3>Holdings & Cost Basis</h3>
              </div>
              <div className="table-actions">
                <input
                  className="inline-search"
                  placeholder="Filter asset…"
                  value={filterText}
                  onChange={(e) => setFilterText(e.target.value)}
                />
                <label className="button button-quiet button-small upload-btn">
                  <Upload size={14} /> Import CSV
                  <input type="file" accept=".csv" hidden onChange={(e) => handleImportCsv(e.target.files?.[0] ?? null)} />
                </label>
                <button type="button" className="button button-quiet button-small" onClick={handleExportCsv}>
                  <Download size={14} /> Export CSV
                </button>
                <button type="button" className="icon-button danger-icon" title="Delete portfolio" onClick={handleDeletePortfolio}>
                  <Trash2 size={15} />
                </button>
              </div>
            </div>

            {filteredHoldings.length === 0 ? (
              <div className="empty-state">
                <h4>No holdings in this portfolio yet.</h4>
                <p>Record a buy or transfer-in transaction, or import a CSV ledger with columns: asset_id, transaction_type, quantity, unit_price_usd.</p>
              </div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Asset</th>
                      <th>Quantity</th>
                      <th>Avg Buy</th>
                      <th>Current Price</th>
                      <th>Allocation</th>
                      <th>Market Value</th>
                      <th>Cost Basis</th>
                      <th>Unrealized P&L</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredHoldings.map((h) => (
                      <tr key={h.asset_id}>
                        <td>
                          <span className="asset-cell">
                            <span className="asset-orb">{h.symbol.slice(0, 2)}</span>
                            <span><b>{h.name}</b><small>{h.symbol}</small></span>
                          </span>
                        </td>
                        <td>{hideBalances ? '••••' : h.quantity.toFixed(6)}</td>
                        <td>{formatMoney(h.avg_buy_price, currency, false, hideBalances)}</td>
                        <td>{formatMoney(h.current_price, currency)}</td>
                        <td>
                          <div className="allocation-cell">
                            <span className="allocation-bar"><i style={{ width: `${Math.min(100, h.allocation_pct)}%`, background: '#8B5CF6' }} /></span>
                            <b>{h.allocation_pct.toFixed(1)}%</b>
                          </div>
                        </td>
                        <td><b>{formatMoney(h.market_value, currency, compact, hideBalances)}</b></td>
                        <td>{formatMoney(h.cost_basis, currency, compact, hideBalances)}</td>
                        <td>
                          <span className={(h.unrealized_pnl ?? 0) >= 0 ? 'positive' : 'negative'}>
                            {formatMoney(h.unrealized_pnl, currency, compact, hideBalances)}
                            <small>{formatPercent(h.unrealized_pnl_pct)}</small>
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="table-footer">
              <SourceBadge tone={summary?.market_status === 'stale' ? 'warning' : 'success'}>
                {summary?.market_source || 'coingecko'} ({summary?.market_status || 'live'})
              </SourceBadge>
              <span>FIFO accounting · FX source: {summary?.fx_source || 'identity'}</span>
            </div>
          </section>
        </>
      )}

      {portfolioModal && (
        <div className="modal-backdrop" onClick={() => setPortfolioModal(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>{portfolioModal === 'create' ? 'Create Portfolio' : 'Rename Portfolio'}</h3>
              <button type="button" className="icon-button" onClick={() => setPortfolioModal(null)}><X size={16} /></button>
            </div>
            <form onSubmit={handlePortfolioSubmit} className="modal-form">
              <label>Name<input required value={pName} onChange={(e) => setPName(e.target.value)} placeholder="Growth Portfolio" /></label>
              <label>Description<input value={pDesc} onChange={(e) => setPDesc(e.target.value)} placeholder="Optional note" /></label>
              <button type="submit" className="button full-width">{portfolioModal === 'create' ? 'Create' : 'Save Changes'}</button>
            </form>
          </div>
        </div>
      )}

      {txModal && (
        <div className="modal-backdrop" onClick={() => setTxModal(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Record Transaction</h3>
              <button type="button" className="icon-button" onClick={() => setTxModal(false)}><X size={16} /></button>
            </div>
            <form onSubmit={handleAddTx} className="modal-form">
              <div className="form-row">
                <label>
                  Cryptocurrency
                  <select
                    value={txForm.asset_id}
                    onChange={(e) => {
                      const c = coins.find((item) => item.asset_id === e.target.value)
                      setTxForm((cur) => ({ ...cur, asset_id: e.target.value, unit_price: c ? String(c.price) : cur.unit_price }))
                    }}
                  >
                    {(coins.length > 0 ? coins : [{ asset_id: 'bitcoin', symbol: 'BTC', name: 'Bitcoin' }, { asset_id: 'ethereum', symbol: 'ETH', name: 'Ethereum' }, { asset_id: 'solana', symbol: 'SOL', name: 'Solana' }]).map((c) => (
                      <option key={c.asset_id} value={c.asset_id}>{c.name} ({c.symbol})</option>
                    ))}
                  </select>
                </label>
                <label>
                  Type
                  <select value={txForm.transaction_type} onChange={(e) => setTxForm((cur) => ({ ...cur, transaction_type: e.target.value as any }))}>
                    <option value="buy">Buy</option>
                    <option value="sell">Sell</option>
                    <option value="transfer_in">Transfer In</option>
                    <option value="transfer_out">Transfer Out</option>
                  </select>
                </label>
              </div>
              <div className="form-row">
                <label>Quantity<input required type="number" step="any" min="0.00000001" value={txForm.quantity} onChange={(e) => setTxForm((cur) => ({ ...cur, quantity: e.target.value }))} placeholder="0.5" /></label>
                <label>Unit price ({txForm.quote_currency})<input required type="number" step="any" min="0" value={txForm.unit_price} onChange={(e) => setTxForm((cur) => ({ ...cur, unit_price: e.target.value }))} /></label>
              </div>
              <div className="form-row">
                <label>Fee ({txForm.quote_currency})<input type="number" step="any" min="0" value={txForm.fee} onChange={(e) => setTxForm((cur) => ({ ...cur, fee: e.target.value }))} /></label>
                <label>Exchange / Source<input value={txForm.exchange} onChange={(e) => setTxForm((cur) => ({ ...cur, exchange: e.target.value }))} placeholder="Coinbase / Ledger" /></label>
              </div>
              <label>Notes<input value={txForm.notes} onChange={(e) => setTxForm((cur) => ({ ...cur, notes: e.target.value }))} placeholder="Optional transaction note" /></label>
              <button type="submit" className="button full-width">Save Transaction</button>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
