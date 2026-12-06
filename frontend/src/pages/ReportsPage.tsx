import { Download, FileText, Plus, Trash2 } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { useAuth } from '../context/AuthContext'
import { createGoal, deleteGoal, downloadPdfReport, extractErrorMessage, fetchGoals, fetchReports } from '../lib/api'
import { formatDateTime, formatMoney } from '../lib/format'

export function ReportsPage() {
  const { activePortfolioId, portfolios, currency } = useAuth()
  const [reports, setReports] = useState<any[]>([])
  const [goals, setGoals] = useState<any[]>([])
  const [busyPdf, setBusyPdf] = useState(false)
  const [error, setError] = useState('')
  const [goalForm, setGoalForm] = useState({
    title: '',
    target_amount: '100000',
    monthly_contribution: '500',
    target_date: '2028-12-31',
    expected_annual_return_pct: 8,
  })

  const load = useCallback(() => {
    fetchReports().then(setReports).catch(() => {})
    fetchGoals().then(setGoals).catch(() => {})
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function handlePdf() {
    if (!activePortfolioId) return
    setBusyPdf(true)
    setError('')
    try {
      const blob = await downloadPdfReport(activePortfolioId)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `cryptovision_portfolio_report.pdf`
      a.click()
      URL.revokeObjectURL(url)
      load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Failed to generate PDF report.'))
    } finally {
      setBusyPdf(false)
    }
  }

  async function handleAddGoal(e: FormEvent) {
    e.preventDefault()
    setError('')
    try {
      await createGoal({
        title: goalForm.title,
        portfolio_id: activePortfolioId,
        target_amount: goalForm.target_amount,
        monthly_contribution: goalForm.monthly_contribution,
        target_date: new Date(goalForm.target_date).toISOString(),
        expected_annual_return_pct: Number(goalForm.expected_annual_return_pct),
      })
      setGoalForm((g) => ({ ...g, title: '' }))
      load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Unable to save goal.'))
    }
  }

  const activeName = portfolios.find((p) => p.id === activePortfolioId)?.name || 'Selected Portfolio'

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="REPORTS & GOAL PLANNER"
        title="Reports & Investment Goals"
        description="Generate verifiable PDF intelligence reports using ReportLab and model contribution-based target projections."
        action={
          <button type="button" className="button button-small" disabled={busyPdf || !activePortfolioId} onClick={handlePdf}>
            <Download size={14} /> {busyPdf ? 'Generating PDF…' : `Generate PDF (${activeName})`}
          </button>
        }
      />

      {error && <div className="form-alert error">{error}</div>}

      <div className="dashboard-grid">
        <section className="panel table-panel">
          <div className="panel-header"><div><span className="eyebrow">GENERATED REPORTS</span><h3>PDF Report History</h3></div><FileText size={16} /></div>
          {reports.length === 0 ? (
            <div className="empty-state"><p>No PDF reports generated yet. Click "Generate PDF" above to export your portfolio summary and risk metrics.</p></div>
          ) : (
            <div className="asset-list">
              {reports.map((r) => (
                <div className="asset-row" key={r.id}>
                  <span className="asset-name">
                    <b>{r.title}</b>
                    <small>{formatDateTime(r.created_at)} · Value: {formatMoney(r.summary?.total_value, r.summary?.currency || currency)} · Risk: {r.summary?.risk_score}/100</small>
                  </span>
                  <span className="eyebrow">{r.format.toUpperCase()}</span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="panel table-panel">
          <div className="panel-header"><div><span className="eyebrow">GOAL PLANNER</span><h3>Projection Calculator</h3></div></div>
          <form onSubmit={handleAddGoal} className="modal-form">
            <label>Goal title<input required value={goalForm.title} onChange={(e) => setGoalForm((g) => ({ ...g, title: e.target.value }))} placeholder="Long-Term Reserve" /></label>
            <div className="form-row">
              <label>Target (USD)<input required type="number" min="1" value={goalForm.target_amount} onChange={(e) => setGoalForm((g) => ({ ...g, target_amount: e.target.value }))} /></label>
              <label>Monthly contrib (USD)<input required type="number" min="0" value={goalForm.monthly_contribution} onChange={(e) => setGoalForm((g) => ({ ...g, monthly_contribution: e.target.value }))} /></label>
            </div>
            <div className="form-row">
              <label>Target date<input required type="date" value={goalForm.target_date} onChange={(e) => setGoalForm((g) => ({ ...g, target_date: e.target.value }))} /></label>
              <label>Assumed annual return %<input required type="number" step="0.5" value={goalForm.expected_annual_return_pct} onChange={(e) => setGoalForm((g) => ({ ...g, expected_annual_return_pct: Number(e.target.value) }))} /></label>
            </div>
            <button type="submit" className="button button-small"><Plus size={14} /> Add Goal</button>
          </form>

          <div className="asset-list">
            {goals.map((g) => (
              <div className="asset-row" key={g.id}>
                <span className="asset-name">
                  <b>{g.title}</b>
                  <small>Projected: {formatMoney(g.projected_value_usd, 'USD')} vs Target: {formatMoney(g.target_amount_usd, 'USD')}</small>
                </span>
                <button type="button" className="icon-button danger-icon" onClick={async () => { await deleteGoal(g.id); load() }}>
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>
    </div>
  )
}
