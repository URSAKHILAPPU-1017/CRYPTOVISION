import { SlidersHorizontal } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { CartesianGrid, ResponsiveContainer, Scatter, ScatterChart, Tooltip, XAxis, YAxis } from 'recharts'
import { AnalyticsHeader } from './shared'
import { MetricCard } from '../components/Analytics'
import { useAuth } from '../context/AuthContext'
import { extractErrorMessage, runOptimization } from '../lib/api'
import { formatMoney } from '../lib/format'

export function OptimizerPage() {
  const { activePortfolioId, currency } = useAuth()
  const [objective, setObjective] = useState<'max_sharpe' | 'min_volatility'>('max_sharpe')
  const [maxWeight, setMaxWeight] = useState(70)
  const [data, setData] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const compute = useCallback(async () => {
    if (!activePortfolioId) return
    setBusy(true)
    setError('')
    try {
      const res = await runOptimization(activePortfolioId, {
        objective,
        min_weight: 0.0,
        max_weight: maxWeight / 100,
        window_days: 90,
      })
      setData(res)
    } catch (err) {
      setError(extractErrorMessage(err, 'Optimization failed.'))
    } finally {
      setBusy(false)
    }
  }, [activePortfolioId, objective, maxWeight])

  useEffect(() => {
    compute()
  }, [compute])

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="MEAN-VARIANCE OPTIMIZER"
        title="Portfolio Optimizer"
        description="Compute minimum-volatility or maximum-Sharpe allocations and efficient frontier tradeoffs from historical returns."
        action={
          <div className="header-actions-row">
            <select className="currency-select" value={objective} onChange={(e) => setObjective(e.target.value as any)}>
              <option value="max_sharpe">Maximize Sharpe Ratio</option>
              <option value="min_volatility">Minimize Volatility</option>
            </select>
            <select className="currency-select" value={maxWeight} onChange={(e) => setMaxWeight(Number(e.target.value))}>
              <option value={50}>Max Weight 50%</option>
              <option value={70}>Max Weight 70%</option>
              <option value={100}>Max Weight 100%</option>
            </select>
            <button type="button" className="button button-small" disabled={busy || !activePortfolioId} onClick={compute}>
              <SlidersHorizontal size={14} /> {busy ? 'Optimizing…' : 'Optimize'}
            </button>
          </div>
        }
      />

      {error && <div className="form-alert error">{error}</div>}

      {data?.status !== 'computed' ? (
        <section className="panel empty-hero-panel">
          <h3>{data?.message || 'Select a portfolio with at least 2 active assets to optimize.'}</h3>
        </section>
      ) : (
        <>
          <div className="metrics-grid">
            <MetricCard label="Current Expected Return" value={`${data.current_portfolio.expected_return_pct}%`} detail={`Vol: ${data.current_portfolio.expected_volatility_pct}% · Sharpe: ${data.current_portfolio.sharpe_ratio}`} accent="blue" />
            <MetricCard label="Optimized Expected Return" value={`${data.optimized_portfolio.expected_return_pct}%`} detail={`Vol: ${data.optimized_portfolio.expected_volatility_pct}% · Sharpe: ${data.optimized_portfolio.sharpe_ratio}`} accent="violet" />
            <MetricCard label="Objective" value={objective === 'max_sharpe' ? 'MAX SHARPE' : 'MIN VOLATILITY'} detail={`Max single weight ${data.constraints.max_weight_pct}%`} accent="gold" />
            <MetricCard label="Historical Window" value={`${data.window_days} DAYS`} detail="Past returns do not guarantee future results" accent="green" />
          </div>

          <div className="dashboard-grid">
            <section className="panel table-panel">
              <div className="panel-header"><div><span className="eyebrow">REBALANCING COMPARISON</span><h3>Current vs Target Weights</h3></div></div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr><th>Asset</th><th>Current %</th><th>Target %</th><th>Delta %</th><th>Est. Rebalance ({currency})</th></tr>
                  </thead>
                  <tbody>
                    {data.allocations.map((row: any) => (
                      <tr key={row.asset_id}>
                        <td><b>{row.name}</b> <small>{row.symbol}</small></td>
                        <td>{row.current_weight_pct}%</td>
                        <td><b>{row.target_weight_pct}%</b></td>
                        <td className={row.rebalance_delta_pct >= 0 ? 'positive' : 'negative'}>{row.rebalance_delta_pct >= 0 ? '+' : ''}{row.rebalance_delta_pct}%</td>
                        <td>{formatMoney(row.rebalance_amount, currency)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="doctor-recs">
                {(data.assumptions || []).map((a: string, i: number) => <p key={i} className="disclaimer-note">{a}</p>)}
              </div>
            </section>

            <section className="panel performance-panel">
              <div className="panel-header"><div><span className="eyebrow">EFFICIENT FRONTIER</span><h3>Risk vs Return Tradeoff</h3></div></div>
              <div className="performance-chart">
                <ResponsiveContainer width="100%" height="100%">
                  <ScatterChart>
                    <CartesianGrid stroke="#293247" strokeDasharray="3 5" opacity={0.45} />
                    <XAxis type="number" dataKey="expected_volatility_pct" name="Volatility" unit="%" tick={{ fill: '#64748B', fontSize: 10 }} />
                    <YAxis type="number" dataKey="expected_return_pct" name="Return" unit="%" tick={{ fill: '#64748B', fontSize: 10 }} />
                    <Tooltip contentStyle={{ background: '#151B2A', border: '1px solid #293247', borderRadius: 10 }} />
                    <Scatter data={data.efficient_frontier} fill="#8B5CF6" />
                  </ScatterChart>
                </ResponsiveContainer>
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  )
}
