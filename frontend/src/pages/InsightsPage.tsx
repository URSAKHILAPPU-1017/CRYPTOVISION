import { BrainCircuit, ShieldCheck, Sparkles } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AnalyticsHeader } from './shared'
import { MetricCard, SourceBadge } from '../components/Analytics'
import { useAuth } from '../context/AuthContext'
import { extractErrorMessage, fetchPortfolioDoctor, fetchPrediction } from '../lib/api'
import { formatDateTime, formatMoney, formatPercent } from '../lib/format'

export function InsightsPage() {
  const { currency, activePortfolioId } = useAuth()
  const [assetId, setAssetId] = useState('bitcoin')
  const [horizon, setHorizon] = useState<1 | 7 | 30>(7)
  const [model, setModel] = useState<'xgboost' | 'random_forest' | 'linear_regression'>('xgboost')
  const [pred, setPred] = useState<any>(null)
  const [doctor, setDoctor] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const runForecast = useCallback(async () => {
    setBusy(true)
    setError('')
    try {
      const data = await fetchPrediction(assetId, horizon, model)
      setPred(data)
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to run model evaluation.'))
    } finally {
      setBusy(false)
    }
  }, [assetId, horizon, model])

  useEffect(() => {
    runForecast()
  }, [runForecast])

  useEffect(() => {
    if (activePortfolioId) {
      fetchPortfolioDoctor(activePortfolioId).then(setDoctor).catch(() => {})
    }
  }, [activePortfolioId])

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="AI / ML ENGINE"
        title="AI Insights & Portfolio Doctor"
        description="Chronologically evaluated price models compared against naive baselines, paired with automated portfolio diagnostics."
        action={
          <div className="header-actions-row">
            <select className="currency-select" value={assetId} onChange={(e) => setAssetId(e.target.value)}>
              <option value="bitcoin">Bitcoin (BTC)</option>
              <option value="ethereum">Ethereum (ETH)</option>
              <option value="solana">Solana (SOL)</option>
              <option value="chainlink">Chainlink (LINK)</option>
            </select>
            <select className="currency-select" value={horizon} onChange={(e) => setHorizon(Number(e.target.value) as 1 | 7 | 30)}>
              <option value={1}>Tomorrow (1D)</option>
              <option value={7}>7 Days</option>
              <option value={30}>30 Days</option>
            </select>
            <select className="currency-select" value={model} onChange={(e) => setModel(e.target.value as any)}>
              <option value="xgboost">XGBoost</option>
              <option value="random_forest">Random Forest</option>
              <option value="linear_regression">Linear Regression (Ridge)</option>
            </select>
            <button type="button" className="button button-small" disabled={busy} onClick={runForecast}>
              <Sparkles size={14} /> {busy ? 'Evaluating…' : 'Run Model'}
            </button>
          </div>
        }
      />

      {error && <div className="form-alert error">{error}</div>}

      {pred?.status === 'computed' ? (
        <>
          <div className="metrics-grid">
            <MetricCard label={`Current ${assetId.toUpperCase()} (${currency})`} value={formatMoney(pred.current_price, currency)} detail={`Model: ${pred.version_tag}`} accent="blue" />
            <MetricCard label={`${horizon}D Forecast (${currency})`} value={formatMoney(pred.predicted_price, currency)} delta={pred.predicted_return_pct} detail={`Range: ${formatMoney(pred.lower_bound, currency)} – ${formatMoney(pred.upper_bound, currency)}`} accent="violet" />
            <MetricCard label="Out-of-sample RMSE" value={formatMoney(pred.evaluation.rmse, currency)} detail={`Baseline RMSE: ${formatMoney(pred.evaluation.baseline_rmse, currency)}`} accent="gold" />
            <MetricCard label="Directional Accuracy" value={`${pred.evaluation.directional_accuracy_pct}%`} detail={`MAE: ${formatMoney(pred.evaluation.mae, currency)} · Beats baseline: ${pred.evaluation.beats_baseline_mae ? 'Yes' : 'No'}`} accent="green" />
          </div>

          <div className="dashboard-grid">
            <section className="panel performance-panel">
              <div className="panel-header">
                <div>
                  <span className="eyebrow">CHRONOLOGICAL VALIDATION (OUT-OF-SAMPLE)</span>
                  <h3>Actual vs Predicted Price ({currency})</h3>
                </div>
                <SourceBadge tone="warning">Experimental ML estimate</SourceBadge>
              </div>
              <div className="performance-chart">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={pred.validation_chart}>
                    <CartesianGrid stroke="#293247" strokeDasharray="3 5" vertical={false} opacity={0.45} />
                    <XAxis dataKey="date" tick={{ fill: '#64748B', fontSize: 10 }} />
                    <YAxis tick={{ fill: '#64748B', fontSize: 10 }} tickFormatter={(v) => formatMoney(Number(v), currency, true)} />
                    <Tooltip contentStyle={{ background: '#151B2A', border: '1px solid #293247', borderRadius: 10 }} />
                    <Line type="monotone" dataKey="actual" stroke="#22C55E" strokeWidth={2} dot={false} name="Actual" />
                    <Line type="monotone" dataKey="predicted" stroke="#8B5CF6" strokeWidth={2} dot={false} name="Predicted" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <div className="chart-footer">
                <span>Trained: {formatDateTime(pred.trained_at)}</span>
                <span>Train/Test samples: {pred.evaluation.train_samples} / {pred.evaluation.test_samples}</span>
              </div>
            </section>

            <section className="panel allocation-panel">
              <div className="panel-header">
                <div><span className="eyebrow">EXPLAINABILITY</span><h3>Feature Importance</h3></div>
                <BrainCircuit size={17} />
              </div>
              <div className="allocation-legend-bars">
                {Object.entries(pred.feature_importance || {}).slice(0, 6).map(([feat, pct]) => (
                  <div className="alloc-bar-row" key={feat}>
                    <div className="alloc-bar-head">
                      <span className="mono">{feat}</span>
                      <span className="mono">{String(pct)}%</span>
                    </div>
                    <div className="allocation-bar wide"><i style={{ width: `${Math.min(100, Number(pct))}%`, background: '#38BDF8' }} /></div>
                  </div>
                ))}
              </div>
              <p className="disclaimer-note">{pred.limitations}</p>
            </section>
          </div>
        </>
      ) : (
        <section className="panel empty-hero-panel">
          <h3>{pred?.message || 'Select an asset and run chronological model evaluation.'}</h3>
        </section>
      )}

      {doctor && (
        <section className="panel table-panel">
          <div className="panel-header">
            <div><span className="eyebrow">AI PORTFOLIO DOCTOR</span><h3>Automated Portfolio Diagnostics · Grade {doctor.health_grade}</h3></div>
            <ShieldCheck size={18} />
          </div>
          <div className="doctor-grid">
            {(doctor.observations || []).map((obs: any, idx: number) => (
              <div key={idx} className={`doctor-card ${obs.severity}`}>
                <b>{obs.title}</b>
                <p>{obs.detail}</p>
              </div>
            ))}
          </div>
          <div className="doctor-recs">
            <span className="eyebrow">RECOMMENDATIONS</span>
            <ul>
              {(doctor.recommendations || []).map((rec: string, i: number) => <li key={i}>{rec}</li>)}
            </ul>
          </div>
        </section>
      )}
    </div>
  )
}
