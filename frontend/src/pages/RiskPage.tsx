import { Activity, ShieldAlert } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AnalyticsHeader } from './shared'
import { RiskGauge, SourceBadge } from '../components/Analytics'
import { useAuth } from '../context/AuthContext'
import { extractErrorMessage, runRiskAnalysis } from '../lib/api'
import { formatMoney } from '../lib/format'

export function RiskPage() {
  const { activePortfolioId, currency } = useAuth()
  const [windowDays, setWindowDays] = useState(90)
  const [btcShock, setBtcShock] = useState(-20)
  const [data, setData] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    if (!activePortfolioId) return
    setBusy(true)
    setError('')
    try {
      const res = await runRiskAnalysis(activePortfolioId, windowDays, { bitcoin: btcShock })
      setData(res)
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to compute risk metrics.'))
    } finally {
      setBusy(false)
    }
  }, [activePortfolioId, windowDays, btcShock])

  useEffect(() => {
    load()
  }, [load])

  const metrics = data?.metrics

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="RISK ENGINE / QUANTITATIVE PORTFOLIO"
        title="Risk Analysis & Stress Testing"
        description="Empirical volatility, Sharpe, Sortino, drawdown, VaR/CVaR, asset correlation, and scenario shocks."
        action={
          <div className="header-actions-row">
            <select className="currency-select" value={windowDays} onChange={(e) => setWindowDays(Number(e.target.value))}>
              <option value={30}>30D Window</option>
              <option value={90}>90D Window</option>
              <option value={180}>180D Window</option>
            </select>
            <button type="button" className="button button-small" disabled={busy || !activePortfolioId} onClick={load}>
              <Activity size={14} /> {busy ? 'Calculating…' : 'Run Stress Test'}
            </button>
          </div>
        }
      />

      {error && <div className="form-alert error">{error}</div>}

      {!activePortfolioId || data?.status === 'empty' ? (
        <section className="panel empty-hero-panel">
          <h3>No active holdings to evaluate</h3>
          <p>Add holdings to your portfolio first to compute volatility, Sharpe, VaR, drawdown, and stress scenarios.</p>
        </section>
      ) : (
        <>
          <section className="risk-hero panel">
            <div>
              <span className="eyebrow">COMPOSITE RISK SCORE</span>
              <h2>{data?.risk_label || 'Calculating exposure…'}</h2>
              <p>Score combines trailing annualized volatility (45%), maximum historical drawdown (30%), and HHI concentration (25%).</p>
              <div className="risk-tags">
                {(data?.assumptions || []).slice(0, 2).map((a: string, idx: number) => (
                  <span key={idx}><i className="risk-tag-dot blue" /> {a}</span>
                ))}
              </div>
            </div>
            <RiskGauge score={data?.risk_score ?? 0} label={data?.risk_label} />
          </section>

          <div className="risk-grid">
            <section className="panel risk-metric-panel">
              <div className="panel-header">
                <div><span className="eyebrow">CORE RISK METRICS</span><h3>Portfolio Statistics ({windowDays}D)</h3></div>
                <SourceBadge tone="success">Calculated</SourceBadge>
              </div>
              <div className="risk-metrics">
                <RiskRow label="Annualized Volatility" value={metrics?.annualized_volatility_pct != null ? `${metrics.annualized_volatility_pct}%` : '—'} note="Daily returns × √365" />
                <RiskRow label="Sharpe Ratio" value={metrics?.sharpe_ratio != null ? String(metrics.sharpe_ratio) : '—'} note="4.0% annual risk-free rate" />
                <RiskRow label="Sortino Ratio" value={metrics?.sortino_ratio != null ? String(metrics.sortino_ratio) : '—'} note="Downside deviation adjusted" />
                <RiskRow label="Maximum Drawdown" value={metrics?.max_drawdown_pct != null ? `${metrics.max_drawdown_pct}%` : '—'} note="Peak-to-trough decline" />
                <RiskRow label="Daily VaR (95%) / CVaR" value={metrics?.var_95_daily_pct != null ? `${metrics.var_95_daily_pct}% / ${metrics.cvar_95_daily_pct}%` : '—'} note="5th percentile & expected shortfall" />
                <RiskRow label="Beta vs BTC / HHI" value={`${metrics?.beta_vs_btc ?? '—'} / ${metrics?.hhi_concentration ?? '—'}`} note={`Effective assets: ${metrics?.effective_assets ?? '—'}`} />
              </div>
            </section>

            <section className="panel stress-panel">
              <div className="panel-header">
                <div><span className="eyebrow">STRESS TESTING</span><h3>Market Shock Scenarios</h3></div>
                <ShieldAlert size={18} />
              </div>
              <div className="scenario-slider">
                <div className="slider-label">
                  <span>-40%</span>
                  <b>Custom Bitcoin Shock: {btcShock}%</b>
                  <span>+20%</span>
                </div>
                <input type="range" min="-40" max="20" step="5" value={btcShock} onChange={(e) => setBtcShock(Number(e.target.value))} />
              </div>
              <div className="stress-list">
                {(data?.stress_tests || []).map((st: any) => (
                  <div key={st.name} className="stress-item">
                    <div>
                      <b>{st.name}</b>
                      <small>{st.description}</small>
                    </div>
                    <div className="stress-impact">
                      <span className={st.estimated_impact >= 0 ? 'positive mono' : 'negative mono'}>
                        {formatMoney(st.estimated_impact, currency)} ({st.estimated_impact_pct}%)
                      </span>
                      <small>Projected: {formatMoney(st.projected_value, currency)}</small>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          </div>

          {data?.drawdown_series?.length > 0 && (
            <div className="risk-grid">
              <section className="panel performance-panel">
                <div className="panel-header"><div><span className="eyebrow">DRAWDOWN CURVE</span><h3>Historical Drawdown (%)</h3></div></div>
                <div className="performance-chart">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={data.drawdown_series}>
                      <CartesianGrid stroke="#293247" strokeDasharray="3 5" vertical={false} opacity={0.45} />
                      <XAxis dataKey="date" tick={{ fill: '#64748B', fontSize: 10 }} />
                      <YAxis tick={{ fill: '#64748B', fontSize: 10 }} tickFormatter={(v) => `${v}%`} />
                      <Tooltip contentStyle={{ background: '#151B2A', border: '1px solid #293247', borderRadius: 10 }} />
                      <Area type="monotone" dataKey="drawdown_pct" stroke="#EF4444" fill="rgba(239,68,68,0.18)" />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="panel table-panel">
                <div className="panel-header"><div><span className="eyebrow">DIVERSIFICATION</span><h3>Asset Correlation Matrix</h3></div></div>
                {data.correlation_matrix?.length > 0 ? (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Asset</th>
                          {data.correlation_matrix.map((row: any) => <th key={row.asset}>{row.asset}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {data.correlation_matrix.map((row: any) => (
                          <tr key={row.asset}>
                            <td><b>{row.asset}</b></td>
                            {Object.entries(row.values).map(([col, val]) => (
                              <td key={col} className={Number(val) > 0.7 ? 'positive' : Number(val) < 0 ? 'negative' : ''}>
                                {String(val)}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="muted-copy">Add multiple assets with historical data to inspect correlations.</p>
                )}
              </section>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function RiskRow({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="risk-metric">
      <span><b>{label}</b><small>{note}</small></span>
      <strong>{value}</strong>
    </div>
  )
}
