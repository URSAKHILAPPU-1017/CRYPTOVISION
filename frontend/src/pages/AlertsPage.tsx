import { Bell, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { useAuth } from '../context/AuthContext'
import {
  api,
  createAlert,
  deleteAlert,
  deleteNotification,
  extractErrorMessage,
  fetchAlerts,
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
  toggleAlert,
} from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { AlertRuleItem, NotificationItem } from '../types'

export function AlertsPage() {
  const { currency } = useAuth()
  const [alerts, setAlerts] = useState<AlertRuleItem[]>([])
  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [form, setForm] = useState({
    asset_id: 'bitcoin',
    symbol: 'BTC',
    alert_type: 'price_above' as AlertRuleItem['alert_type'],
    threshold_value: '',
    cooldown_minutes: 60,
  })

  const load = useCallback(() => {
    fetchAlerts().then(setAlerts).catch(() => {})
    fetchNotifications(false).then((res) => setNotifications(res.items || [])).catch(() => {})
  }, [])

  useEffect(() => {
    load()
  }, [load])

  async function handleCreate(e: FormEvent) {
    e.preventDefault()
    setError('')
    setNotice('')
    try {
      await createAlert({
        asset_id: form.alert_type.startsWith('portfolio') ? undefined : form.asset_id,
        symbol: form.alert_type.startsWith('portfolio') ? undefined : form.symbol,
        alert_type: form.alert_type,
        threshold_value: form.threshold_value,
        currency,
        cooldown_minutes: form.cooldown_minutes,
      })
      setForm((f) => ({ ...f, threshold_value: '' }))
      setNotice('Alert rule created.')
      load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not create alert.'))
    }
  }

  async function evaluateNow() {
    setError('')
    try {
      const { data } = await api.post('/alerts/evaluate', {})
      setNotice(`Evaluated alerts: ${data.triggered_count} triggered.`)
      load()
    } catch (err) {
      setError(extractErrorMessage(err, 'Evaluation failed.'))
    }
  }

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="MONITORING / ALERTS & NOTIFICATIONS"
        title="Alerts & Notification Center"
        description="Configure price, volatility, and portfolio value thresholds with cooldown protection."
        action={
          <button type="button" className="button button-quiet button-small" onClick={evaluateNow}>
            <RefreshCw size={14} /> Evaluate Rules Now
          </button>
        }
      />

      {error && <div className="form-alert error">{error}</div>}
      {notice && <div className="form-alert success">{notice}</div>}

      <div className="dashboard-grid">
        <section className="panel table-panel">
          <div className="panel-header"><div><span className="eyebrow">CREATE ALERT RULE</span><h3>New Price / Portfolio Alert</h3></div></div>
          <form onSubmit={handleCreate} className="modal-form">
            <div className="form-row">
              <label>
                Condition
                <select value={form.alert_type} onChange={(e) => setForm((f) => ({ ...f, alert_type: e.target.value as any }))}>
                  <option value="price_above">Asset Price Above</option>
                  <option value="price_below">Asset Price Below</option>
                  <option value="pct_change_24h">24h % Change Above</option>
                  <option value="portfolio_value_above">Portfolio Value Above</option>
                  <option value="portfolio_value_below">Portfolio Value Below</option>
                </select>
              </label>
              {!form.alert_type.startsWith('portfolio') && (
                <label>
                  Asset
                  <select
                    value={form.asset_id}
                    onChange={(e) => {
                      const symMap: Record<string, string> = { bitcoin: 'BTC', ethereum: 'ETH', solana: 'SOL', chainlink: 'LINK' }
                      setForm((f) => ({ ...f, asset_id: e.target.value, symbol: symMap[e.target.value] || e.target.value.toUpperCase() }))
                    }}
                  >
                    <option value="bitcoin">Bitcoin (BTC)</option>
                    <option value="ethereum">Ethereum (ETH)</option>
                    <option value="solana">Solana (SOL)</option>
                    <option value="chainlink">Chainlink (LINK)</option>
                  </select>
                </label>
              )}
            </div>
            <div className="form-row">
              <label>
                Threshold ({form.alert_type === 'pct_change_24h' ? '%' : currency})
                <input required type="number" step="any" min="0.01" value={form.threshold_value} onChange={(e) => setForm((f) => ({ ...f, threshold_value: e.target.value }))} placeholder="70000" />
              </label>
              <label>
                Cooldown (minutes)
                <input required type="number" min="5" max="1440" value={form.cooldown_minutes} onChange={(e) => setForm((f) => ({ ...f, cooldown_minutes: Number(e.target.value) }))} />
              </label>
            </div>
            <button type="submit" className="button button-small"><Plus size={14} /> Save Alert Rule</button>
          </form>

          <div className="asset-list">
            {alerts.map((r) => (
              <div className="asset-row" key={r.id}>
                <span className="asset-name">
                  <b>{r.symbol || 'PORTFOLIO'} · {r.alert_type.replace(/_/g, ' ').toUpperCase()}</b>
                  <small>Threshold: {r.threshold_value} {r.alert_type === 'pct_change_24h' ? '%' : r.currency} · Cooldown: {r.cooldown_minutes}m</small>
                </span>
                <div className="table-row-actions">
                  <button type="button" className="button button-quiet button-small" onClick={async () => { await toggleAlert(r.id, !r.is_enabled); load() }}>
                    {r.is_enabled ? 'Enabled' : 'Paused'}
                  </button>
                  <button type="button" className="icon-button danger-icon" onClick={async () => { await deleteAlert(r.id); load() }}>
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="panel table-panel">
          <div className="panel-header">
            <div><span className="eyebrow">HISTORY</span><h3>Notifications</h3></div>
            <button type="button" className="text-link inline-btn" onClick={async () => { await markAllNotificationsRead(); load() }}>
              <Bell size={14} /> Mark all read
            </button>
          </div>
          <div className="asset-list">
            {notifications.map((n) => (
              <div className={`asset-row ${n.is_read ? '' : 'unread-row'}`} key={n.id}>
                <span className="asset-name" onClick={async () => { if (!n.is_read) { await markNotificationRead(n.id); load() } }}>
                  <b>{n.title}</b>
                  <small>{n.message} · {formatDateTime(n.created_at)}</small>
                </span>
                <button type="button" className="icon-button danger-icon" onClick={async () => { await deleteNotification(n.id); load() }}>
                  <Trash2 size={14} />
                </button>
              </div>
            ))}
            {notifications.length === 0 && <div className="dropdown-empty">No notifications in history.</div>}
          </div>
        </section>
      </div>
    </div>
  )
}
