import { ArrowUpRight, Plus, RefreshCw, TrendingUp, WalletCards, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { MetricCard, PerformanceChart, SourceBadge } from '../components/Analytics'
import { useAuth } from '../context/AuthContext'
import {
  createPortfolio,
  extractErrorMessage,
  fetchMarketOverview,
  fetchNewsSentiment,
  fetchNotifications,
  fetchPortfolioPerformance,
  fetchPortfolioSummary,
  fetchWatchlist,
} from '../lib/api'
import { formatDateTime, formatMoney, formatPercent } from '../lib/format'
import type { MarketOverview, NotificationItem, PortfolioSummary } from '../types'

const ALLOC_COLORS = ['#EAB308', '#A78BFA', '#38BDF8', '#22C55E', '#F97316', '#64748B']

export function DashboardPage() {
  const { user, currency, hideBalances, numberFormat, portfolios, activePortfolioId, setActivePortfolioId, refreshPortfolios } = useAuth()
  const compact = numberFormat === 'compact'

  const [summary, setSummary] = useState<PortfolioSummary | null>(null)
  const [perfPoints, setPerfPoints] = useState<Array<{ label: string; value: number; benchmark?: number | null }>>([])
  const [days, setDays] = useState<30 | 90 | 365>(30)
  const [market, setMarket] = useState<MarketOverview | null>(null)
  const [watchlist, setWatchlist] = useState<Array<{ asset_id: string; symbol: string; name: string; price: number | null; change_24h_pct: number | null }>>([])
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [newsArticles, setNewsArticles] = useState<Array<{ id: string; title: string; source: string; url: string; sentiment: { label: string } }>>([])
  const [loading, setLoading] = useState(true)

  const [createOpen, setCreateOpen] = useState(false)
  const [newName, setNewName] = useState('')
  const [newDesc, setNewDesc] = useState('')
  const [createErr, setCreateErr] = useState('')

  const loadDashboard = useCallback(async (forceMarketRefresh = false) => {
    setLoading(true)
    try {
      const [mkt, wl, notifs, news] = await Promise.allSettled([
        fetchMarketOverview(currency, forceMarketRefresh),
        fetchWatchlist(),
        fetchNotifications(false),
        fetchNewsSentiment(false),
      ])
      if (mkt.status === 'fulfilled') setMarket(mkt.value)
      if (wl.status === 'fulfilled') setWatchlist(wl.value.items || [])
      if (notifs.status === 'fulfilled') setNotifications(notifs.value.items || [])
      if (news.status === 'fulfilled') setNewsArticles((news.value.articles || []).slice(0, 4))

      if (activePortfolioId) {
        const [sum, perf] = await Promise.all([
          fetchPortfolioSummary(activePortfolioId, currency),
          fetchPortfolioPerformance(activePortfolioId, days, currency),
        ])
        setSummary(sum)
        setPerfPoints(perf.points || [])
      } else {
        setSummary(null)
        setPerfPoints([])
      }
    } finally {
      setLoading(false)
    }
  }, [activePortfolioId, currency, days])

  useEffect(() => {
    loadDashboard(false)
    const intervalMs = Number(import.meta.env.VITE_MARKET_REFRESH_MS || 45000)
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        loadDashboard(false)
      }
    }, Math.max(15000, intervalMs))
    return () => window.clearInterval(timer)
  }, [loadDashboard])

  async function handleCreatePortfolio(e: FormEvent) {
    e.preventDefault()
    setCreateErr('')
    try {
      const created = await createPortfolio(newName, newDesc)
      await refreshPortfolios()
      setActivePortfolioId(created.id)
      setCreateOpen(false)
      setNewName('')
      setNewDesc('')
    } catch (err) {
      setCreateErr(extractErrorMessage(err, 'Could not create portfolio.'))
    }
  }

  const firstName = (user?.full_name || user?.username || 'Investor').split(' ')[0]
  const topPerformer = summary?.holdings.slice().sort((a, b) => (b.unrealized_pnl_pct ?? -999) - (a.unrealized_pnl_pct ?? -999))[0]
  const worstPerformer = summary?.holdings.slice().sort((a, b) => (a.unrealized_pnl_pct ?? 999) - (b.unrealized_pnl_pct ?? 999))[0]

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="COMMAND CENTER / OVERVIEW"
        title={`Welcome back, ${firstName}.`}
        description="Real-time market telemetry, FIFO portfolio accounting, and verified financial intelligence."
        action={
          <div className="header-actions-row">
            <button type="button" className="button button-quiet button-small" onClick={() => loadDashboard(true)}>
              <RefreshCw size={14} /> Refresh
            </button>
            <Link to="/app/portfolio" className="button button-small">
              <Plus size={14} /> {portfolios.length === 0 ? 'Create Portfolio' : 'Manage Portfolio'}
            </Link>
          </div>
        }
      />

      {market?.warning && (
        <div className="preview-banner">
          <span className="preview-badge">STALE DATA WARNING</span>
          <span>{market.warning}</span>
          <span>Last updated {formatDateTime(market.updated_at)}</span>
        </div>
      )}

      {portfolios.length === 0 || (summary && summary.is_empty) ? (
        <section className="panel empty-hero-panel">
          <div className="empty-orbit"><span /></div>
          <span className="eyebrow">PORTFOLIO INITIALIZATION</span>
          <h2>Your portfolio is ready to begin.</h2>
          <p>
            {portfolios.length === 0
              ? 'Create your first portfolio and record buy, sell, or transfer transactions to calculate real FIFO cost basis, P&L, and risk exposure.'
              : `Portfolio "${summary?.portfolio_name}" has no recorded transactions yet. Add your first transaction to calculate live valuation and analytics.`}
          </p>
          <div className="hero-actions-center">
            {portfolios.length === 0 ? (
              <button type="button" className="button" onClick={() => setCreateOpen(true)}>
                <WalletCards size={16} /> Create Your First Portfolio
              </button>
            ) : (
              <Link to="/app/portfolio" className="button">
                <Plus size={16} /> Record First Transaction
              </Link>
            )}
            <Link to="/app/explore" className="button button-quiet">Explore Live Markets</Link>
          </div>
        </section>
      ) : (
        <>
          <div className="metrics-grid">
            <MetricCard
              label={`Portfolio value (${currency})`}
              value={formatMoney(summary?.total_value, currency, compact, hideBalances)}
              delta={summary?.today_pnl_pct}
              detail={`${formatMoney(summary?.today_pnl, currency, compact, hideBalances)} today`}
              icon={TrendingUp}
              accent="violet"
            />
            <MetricCard
              label="Total invested (FIFO)"
              value={formatMoney(summary?.invested, currency, compact, hideBalances)}
              detail={`${summary?.holdings.length ?? 0} active asset(s)`}
              accent="blue"
            />
            <MetricCard
              label="Unrealized P&L"
              value={formatMoney(summary?.unrealized_pnl, currency, compact, hideBalances)}
              delta={summary?.unrealized_pnl_pct}
              detail="vs FIFO cost basis"
              accent="green"
            />
            <MetricCard
              label="Realized P&L"
              value={formatMoney(summary?.realized_pnl, currency, compact, hideBalances)}
              detail={topPerformer ? `Top: ${topPerformer.symbol} (${formatPercent(topPerformer.unrealized_pnl_pct)})` : 'All-time closed lots'}
              accent="gold"
            />
          </div>

          <div className="dashboard-grid">
            <section className="panel performance-panel">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">PORTFOLIO PERFORMANCE / {currency}</span>
                  <h2>
                    {formatMoney(summary?.total_value, currency, false, hideBalances)}{' '}
                    {summary && (
                      <span className={summary.today_pnl >= 0 ? 'inline-positive' : 'inline-negative'}>
                        {summary.today_pnl >= 0 ? '+' : ''}{formatMoney(summary.today_pnl, currency, false, hideBalances)} today
                      </span>
                    )}
                  </h2>
                </div>
                <div className="segmented-control">
                  {([30, 90, 365] as const).map((d) => (
                    <button key={d} type="button" className={days === d ? 'active' : ''} onClick={() => setDays(d)}>
                      {d === 365 ? '1Y' : `${d}D`}
                    </button>
                  ))}
                </div>
              </div>
              {perfPoints.length > 0 ? (
                <PerformanceChart data={perfPoints} currency={currency} />
              ) : (
                <div className="empty-state compact-empty">
                  <p>{loading ? 'Loading historical performance…' : 'Performance history populates once price history for your assets is fetched.'}</p>
                </div>
              )}
              <div className="chart-footer">
                <SourceBadge tone={summary?.market_status === 'stale' ? 'warning' : 'success'}>
                  {summary?.market_source || 'coingecko'} ({summary?.market_status || 'live'})
                </SourceBadge>
                <span>Updated {formatDateTime(summary?.market_updated_at)}</span>
                <span className="benchmark-key"><i /> Portfolio <i className="muted" /> BTC benchmark</span>
              </div>
            </section>

            <section className="panel allocation-panel">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">ASSET ALLOCATION</span>
                  <h3>Portfolio Breakdown</h3>
                </div>
                {worstPerformer && (
                  <span className="eyebrow">
                    Worst: {worstPerformer.symbol} ({formatPercent(worstPerformer.unrealized_pnl_pct)})
                  </span>
                )}
              </div>
              <div className="allocation-legend-bars">
                {summary?.holdings.map((h, idx) => (
                  <div className="alloc-bar-row" key={h.asset_id}>
                    <div className="alloc-bar-head">
                      <span><i className="legend-dot" style={{ background: ALLOC_COLORS[idx % ALLOC_COLORS.length] }} /> <b>{h.symbol}</b> {h.name}</span>
                      <span className="mono">{h.allocation_pct.toFixed(1)}% · {formatMoney(h.market_value, currency, compact, hideBalances)}</span>
                    </div>
                    <div className="allocation-bar wide">
                      <i style={{ width: `${Math.min(100, h.allocation_pct)}%`, background: ALLOC_COLORS[idx % ALLOC_COLORS.length] }} />
                    </div>
                  </div>
                ))}
              </div>
              <Link to="/app/portfolio" className="panel-link">Manage holdings & FIFO lots <ArrowUpRight size={14} /></Link>
            </section>
          </div>
        </>
      )}

      {/* Live Market Snapshot Row */}
      <div className="metrics-grid">
        <MetricCard
          label={`Bitcoin (BTC) · ${currency}`}
          value={formatMoney(market?.btc?.price, currency, false, false)}
          delta={market?.btc?.change_24h_pct}
          detail={market ? `${market.source} · ${market.status}` : 'Loading'}
          accent="gold"
        />
        <MetricCard
          label={`Ethereum (ETH) · ${currency}`}
          value={formatMoney(market?.eth?.price, currency, false, false)}
          delta={market?.eth?.change_24h_pct}
          detail={market ? `Updated ${formatDateTime(market.updated_at)}` : 'Loading'}
          accent="violet"
        />
        <MetricCard
          label={`Tracked Market Cap (${currency})`}
          value={formatMoney(market?.total_market_cap, currency, true, false)}
          detail="Top tracked assets"
          accent="blue"
        />
        <MetricCard
          label={`24h Trading Volume (${currency})`}
          value={formatMoney(market?.total_volume_24h, currency, true, false)}
          detail={market?.status === 'stale' ? 'Stale cached feed' : 'Live CoinGecko feed'}
          accent="green"
        />
      </div>

      {/* Lower Grid: Watchlist + Recent Transactions + News & Notifications */}
      <div className="dashboard-grid lower">
        <section className="panel holdings-panel">
          <div className="panel-header">
            <div><span className="eyebrow">WATCHLIST & TOP MOVERS</span><h3>Market Focus</h3></div>
            <Link to="/app/explore" className="panel-link">Explore markets <ArrowUpRight size={14} /></Link>
          </div>
          <div className="asset-list">
            {(watchlist.length > 0 ? watchlist.slice(0, 5) : (market?.coins || []).slice(0, 5).map((c) => ({
              asset_id: c.asset_id, symbol: c.symbol, name: c.name, price: c.price, change_24h_pct: c.change_24h_pct,
            }))).map((asset) => (
              <Link to={`/app/explore/${asset.asset_id}`} className="asset-row" key={asset.asset_id}>
                <span className="asset-orb">{asset.symbol.slice(0, 2)}</span>
                <span className="asset-name"><b>{asset.name}</b><small>{asset.symbol} / {currency}</small></span>
                <span className="asset-price">
                  <b>{formatMoney(asset.price, currency)}</b>
                  <small className={(asset.change_24h_pct ?? 0) >= 0 ? 'positive' : 'negative'}>{formatPercent(asset.change_24h_pct)}</small>
                </span>
              </Link>
            ))}
          </div>
        </section>

        <section className="panel holdings-panel">
          <div className="panel-header">
            <div><span className="eyebrow">ACTIVITY & INTELLIGENCE</span><h3>Recent Transactions & Alerts</h3></div>
            <Link to="/app/transactions" className="panel-link">All transactions <ArrowUpRight size={14} /></Link>
          </div>
          <div className="asset-list">
            {summary?.recent_transactions.slice(0, 4).map((tx) => (
              <div className="asset-row" key={tx.id}>
                <span className="asset-orb">{tx.symbol.slice(0, 2)}</span>
                <span className="asset-name">
                  <b>{tx.transaction_type.toUpperCase()} {tx.quantity} {tx.symbol}</b>
                  <small>{formatDateTime(tx.occurred_at)}</small>
                </span>
                <span className="asset-price">
                  <b>{formatMoney((tx.unit_price || 0) * tx.quantity, currency, false, hideBalances)}</b>
                  <small>{tx.exchange || 'Manual entry'}</small>
                </span>
              </div>
            ))}
            {(!summary || summary.recent_transactions.length === 0) && notifications.slice(0, 3).map((n) => (
              <div className="asset-row" key={n.id}>
                <span className="asset-name"><b>{n.title}</b><small>{n.message}</small></span>
                <span className="eyebrow">{n.category}</span>
              </div>
            ))}
          </div>
          {newsArticles.length > 0 && (
            <div className="mini-news">
              <span className="eyebrow">LATEST MARKET NEWS</span>
              {newsArticles.slice(0, 2).map((a) => (
                <a key={a.id} href={a.url} target="_blank" rel="noreferrer" className="mini-news-item">
                  <span>{a.title}</span>
                  <small>{a.source} · {a.sentiment.label}</small>
                </a>
              ))}
            </div>
          )}
        </section>
      </div>

      {createOpen && (
        <div className="modal-backdrop" onClick={() => setCreateOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Create Your First Portfolio</h3>
              <button type="button" className="icon-button" onClick={() => setCreateOpen(false)}><X size={16} /></button>
            </div>
            {createErr && <div className="form-alert error">{createErr}</div>}
            <form onSubmit={handleCreatePortfolio} className="modal-form">
              <label>Portfolio name<input required value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Long-Term Core" /></label>
              <label>Description (optional)<input value={newDesc} onChange={(e) => setNewDesc(e.target.value)} placeholder="Primary BTC & ETH cold storage" /></label>
              <button type="submit" className="button full-width">Create Portfolio</button>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
