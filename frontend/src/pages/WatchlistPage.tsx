import { ArrowUpRight, Plus, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { AnalyticsHeader } from './shared'
import { useAuth } from '../context/AuthContext'
import { addToWatchlist, fetchMarketCoins, fetchWatchlist, removeFromWatchlist } from '../lib/api'
import { formatMoney, formatPercent } from '../lib/format'
import type { MarketCoin } from '../types'

export function WatchlistPage() {
  const { currency } = useAuth()
  const [items, setItems] = useState<Array<{ id: string; asset_id: string; symbol: string; name: string; price: number | null; change_24h_pct: number | null }>>([])
  const [coins, setCoins] = useState<MarketCoin[]>([])
  const [selected, setSelected] = useState('bitcoin')

  const load = useCallback(() => {
    fetchWatchlist().then((res) => setItems(res.items || [])).catch(() => {})
  }, [])

  useEffect(() => {
    load()
    fetchMarketCoins(undefined, currency).then((res) => setCoins(res.coins || [])).catch(() => {})
  }, [load, currency])

  async function handleAdd() {
    const c = coins.find((item) => item.asset_id === selected)
    await addToWatchlist(selected, c?.symbol, c?.name)
    load()
  }

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="WATCHLIST / TRACKED ASSETS"
        title="Your Watchlist"
        description="Monitor target cryptocurrencies alongside your active display currency."
        action={
          <div className="header-actions-row">
            <select className="currency-select" value={selected} onChange={(e) => setSelected(e.target.value)}>
              {(coins.length > 0 ? coins : [{ asset_id: 'bitcoin', symbol: 'BTC', name: 'Bitcoin' }, { asset_id: 'ethereum', symbol: 'ETH', name: 'Ethereum' }, { asset_id: 'solana', symbol: 'SOL', name: 'Solana' }]).map((c) => (
                <option key={c.asset_id} value={c.asset_id}>{c.name} ({c.symbol})</option>
              ))}
            </select>
            <button type="button" className="button button-small" onClick={handleAdd}><Plus size={14} /> Add</button>
          </div>
        }
      />

      <section className="panel table-panel">
        {items.length === 0 ? (
          <div className="empty-state">
            <h4>Your watchlist is empty.</h4>
            <p>Add assets above or star any cryptocurrency from Explore Markets.</p>
          </div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Asset</th><th>Price ({currency})</th><th>24h Change</th><th>Actions</th></tr>
              </thead>
              <tbody>
                {items.map((item) => (
                  <tr key={item.id}>
                    <td><b>{item.name}</b> <small>{item.symbol}</small></td>
                    <td>{formatMoney(item.price, currency)}</td>
                    <td className={(item.change_24h_pct ?? 0) >= 0 ? 'positive' : 'negative'}>{formatPercent(item.change_24h_pct)}</td>
                    <td>
                      <div className="table-row-actions">
                        <Link to={`/app/explore/${item.asset_id}`} className="icon-button"><ArrowUpRight size={15} /></Link>
                        <button type="button" className="icon-button danger-icon" onClick={async () => { await removeFromWatchlist(item.asset_id); load() }}>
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
    </div>
  )
}
