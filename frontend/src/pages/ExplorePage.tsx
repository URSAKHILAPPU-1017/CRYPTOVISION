import { ArrowLeft, ArrowUpRight, RefreshCw, Search, Star, TrendingDown, TrendingUp } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AnalyticsHeader } from './shared'
import { MetricCard, PerformanceChart, SourceBadge } from '../components/Analytics'
import { useAuth } from '../context/AuthContext'
import { addToWatchlist, fetchCoinDetail, fetchMarketOverview, fetchWatchlist, removeFromWatchlist } from '../lib/api'
import { formatDateTime, formatMoney, formatPercent } from '../lib/format'
import type { MarketCoin, MarketOverview } from '../types'

export function ExplorePage() {
  const { coinId } = useParams<{ coinId?: string }>()
  if (coinId) {
    return <CoinDetailView coinId={coinId} />
  }
  return <MarketDirectoryView />
}

function MarketDirectoryView() {
  const { currency, numberFormat } = useAuth()
  const compact = numberFormat === 'compact'
  const [overview, setOverview] = useState<MarketOverview | null>(null)
  const [watchlistIds, setWatchlistIds] = useState<Set<string>>(new Set())
  const [search, setSearch] = useState('')
  const [tab, setTab] = useState<'all' | 'gainers' | 'losers' | 'trending'>('all')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (refresh = false) => {
    setBusy(true)
    try {
      const [ov, wl] = await Promise.all([fetchMarketOverview(currency, refresh), fetchWatchlist().catch(() => ({ items: [] }))])
      setOverview(ov)
      setWatchlistIds(new Set((wl.items || []).map((i: { asset_id: string }) => i.asset_id)))
    } finally {
      setBusy(false)
    }
  }, [currency])

  useEffect(() => {
    load(false)
    const intervalMs = Number(import.meta.env.VITE_MARKET_REFRESH_MS || 45000)
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') {
        load(false)
      }
    }, Math.max(15000, intervalMs))
    return () => window.clearInterval(timer)
  }, [load])

  async function toggleWatch(coin: MarketCoin) {
    if (watchlistIds.has(coin.asset_id)) {
      await removeFromWatchlist(coin.asset_id)
      setWatchlistIds((prev) => { const n = new Set(prev); n.delete(coin.asset_id); return n })
    } else {
      await addToWatchlist(coin.asset_id, coin.symbol, coin.name)
      setWatchlistIds((prev) => new Set(prev).add(coin.asset_id))
    }
  }

  const baseList =
    tab === 'gainers'
      ? overview?.gainers || []
      : tab === 'losers'
      ? overview?.losers || []
      : tab === 'trending'
      ? overview?.trending || []
      : overview?.coins || []

  const filtered = baseList.filter(
    (c) => !search.trim() || c.name.toLowerCase().includes(search.toLowerCase()) || c.symbol.toLowerCase().includes(search.toLowerCase()),
  )

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="EXPLORE / CRYPTOCURRENCY MARKETS"
        title="Market Intelligence"
        description="Near-real-time prices, 24h momentum, gainers/losers, and technical analytics powered by CoinGecko."
        action={
          <button type="button" className="button button-quiet button-small" disabled={busy} onClick={() => load(true)}>
            <RefreshCw size={14} className={busy ? 'spin' : ''} /> {busy ? 'Refreshing…' : 'Refresh Market'}
          </button>
        }
      />

      {overview?.warning && (
        <div className="preview-banner">
          <span className="preview-badge">{overview.status.toUpperCase()}</span>
          <span>{overview.warning}</span>
          <span>Updated {formatDateTime(overview.updated_at)}</span>
        </div>
      )}

      <div className="metrics-grid compact-metrics">
        <MetricCard label={`Total Market Cap (${currency})`} value={formatMoney(overview?.total_market_cap, currency, true)} detail={overview ? `Source: ${overview.source}` : ''} accent="violet" />
        <MetricCard label={`24h Volume (${currency})`} value={formatMoney(overview?.total_volume_24h, currency, true)} detail={overview ? `Updated ${formatDateTime(overview.updated_at)}` : ''} accent="blue" />
        <MetricCard label="Feed Status" value={(overview?.status || 'loading').toUpperCase()} detail={`Auto-refresh every ${Math.round(Number(import.meta.env.VITE_MARKET_REFRESH_MS || 45000) / 1000)}s`} accent={overview?.status === 'stale' ? 'gold' : 'green'} />
      </div>

      <section className="panel table-panel">
        <div className="panel-header wrap-header">
          <div className="segmented-control">
            {(['all', 'trending', 'gainers', 'losers'] as const).map((t) => (
              <button key={t} type="button" className={tab === t ? 'active' : ''} onClick={() => setTab(t)}>
                {t.toUpperCase()}
              </button>
            ))}
          </div>
          <div className="search-field">
            <Search size={15} />
            <input placeholder="Filter by coin or symbol…" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
        </div>

        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>#</th>
                <th>Asset</th>
                <th>Price ({currency})</th>
                <th>24h Change</th>
                <th>24h High / Low</th>
                <th>Market Cap</th>
                <th>24h Volume</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((coin) => (
                <tr key={coin.asset_id}>
                  <td>{coin.market_cap_rank ?? '—'}</td>
                  <td>
                    <Link to={`/app/explore/${coin.asset_id}`} className="asset-cell">
                      <span className="asset-orb">{coin.symbol.slice(0, 2)}</span>
                      <span><b>{coin.name}</b><small>{coin.symbol}</small></span>
                    </Link>
                  </td>
                  <td><b>{formatMoney(coin.price, currency)}</b></td>
                  <td>
                    <span className={coin.change_24h_pct >= 0 ? 'positive' : 'negative'}>
                      {coin.change_24h_pct >= 0 ? <TrendingUp size={13} /> : <TrendingDown size={13} />} {formatPercent(coin.change_24h_pct)}
                    </span>
                  </td>
                  <td><small>{formatMoney(coin.high_24h, currency, compact)} / {formatMoney(coin.low_24h, currency, compact)}</small></td>
                  <td>{formatMoney(coin.market_cap, currency, true)}</td>
                  <td>{formatMoney(coin.volume_24h, currency, true)}</td>
                  <td>
                    <div className="table-row-actions">
                      <button type="button" className="icon-button" title="Toggle watchlist" onClick={() => toggleWatch(coin)}>
                        <Star size={15} fill={watchlistIds.has(coin.asset_id) ? '#EAB308' : 'none'} color={watchlistIds.has(coin.asset_id) ? '#EAB308' : 'currentColor'} />
                      </button>
                      <Link to={`/app/explore/${coin.asset_id}`} className="icon-button" title="View asset details">
                        <ArrowUpRight size={15} />
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={8}><div className="dropdown-empty">No matching cryptocurrencies found.</div></td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        <div className="table-footer">
          <SourceBadge tone={overview?.status === 'stale' ? 'warning' : 'success'}>
            {overview?.source || 'coingecko'} ({overview?.status || 'loading'})
          </SourceBadge>
          <span>Last updated: {formatDateTime(overview?.updated_at)}</span>
        </div>
      </section>
    </div>
  )
}

function CoinDetailView({ coinId }: { coinId: string }) {
  const { currency } = useAuth()
  const [days, setDays] = useState<30 | 90 | 180>(90)
  const [detail, setDetail] = useState<any>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    fetchCoinDetail(coinId, currency, days)
      .then(setDetail)
      .finally(() => setLoading(false))
  }, [coinId, currency, days])

  const coin: MarketCoin | undefined = detail?.coin
  const ind = detail?.indicators

  return (
    <div className="page-stack">
      <Link to="/app/explore" className="inline-link"><ArrowLeft size={14} /> Back to Explore Markets</Link>
      {loading && !coin ? (
        <section className="panel empty-hero-panel"><p>Loading market data for {coinId}…</p></section>
      ) : !coin ? (
        <section className="panel empty-hero-panel"><h3>Asset details unavailable</h3><p>Could not fetch {coinId} from provider.</p></section>
      ) : (
        <>
          <AnalyticsHeader
            eyebrow={`ASSET INTELLIGENCE / ${coin.symbol}`}
            title={`${coin.name} (${coin.symbol})`}
            description={`Rank #${coin.market_cap_rank ?? '—'} · Source: ${detail.source} (${detail.status}) · Updated ${formatDateTime(detail.updated_at)}`}
          />

          <div className="metrics-grid">
            <MetricCard label={`Price (${currency})`} value={formatMoney(coin.price, currency)} delta={coin.change_24h_pct} detail="24h change" accent="violet" />
            <MetricCard label="24h High / Low" value={formatMoney(coin.high_24h, currency)} detail={`Low: ${formatMoney(coin.low_24h, currency)}`} accent="blue" />
            <MetricCard label="Market Cap" value={formatMoney(coin.market_cap, currency, true)} detail={`Circulating: ${coin.circulating_supply ? Math.round(coin.circulating_supply).toLocaleString() : '—'}`} accent="gold" />
            <MetricCard label="24h Volume" value={formatMoney(coin.volume_24h, currency, true)} detail={`Technical signal: ${(ind?.signal || 'neutral').toUpperCase()}`} accent="green" />
          </div>

          <section className="panel performance-panel">
            <div className="panel-header">
              <div><span className="eyebrow">HISTORICAL PRICE ({currency})</span><h3>{coin.name} Price Trajectory</h3></div>
              <div className="segmented-control">
                {([30, 90, 180] as const).map((d) => (
                  <button key={d} type="button" className={days === d ? 'active' : ''} onClick={() => setDays(d)}>{d}D</button>
                ))}
              </div>
            </div>
            <PerformanceChart
              data={(detail.history || []).map((pt: { date: string; price: number }) => ({ label: pt.date.slice(5), value: pt.price }))}
              currency={currency}
            />
          </section>

          {ind && (
            <section className="panel table-panel">
              <div className="panel-header"><div><span className="eyebrow">TECHNICAL INDICATORS</span><h3>Computed Quantitative Signals</h3></div></div>
              <div className="metrics-grid">
                <MetricCard label="RSI (14)" value={ind.rsi_14 !== null ? String(ind.rsi_14) : '—'} detail="Overbought >70 · Oversold <30" />
                <MetricCard label="SMA 20 / 50" value={formatMoney(ind.sma_20, currency)} detail={`SMA 50: ${formatMoney(ind.sma_50, currency)}`} accent="blue" />
                <MetricCard label="MACD / Signal" value={ind.macd !== null ? String(ind.macd) : '—'} detail={`Signal: ${ind.macd_signal ?? '—'}`} accent="violet" />
                <MetricCard label="30D Ann. Volatility" value={ind.volatility_30d_pct !== null ? `${ind.volatility_30d_pct}%` : '—'} detail={`Overall: ${ind.signal}`} accent="gold" />
              </div>
            </section>
          )}
        </>
      )}
    </div>
  )
}
