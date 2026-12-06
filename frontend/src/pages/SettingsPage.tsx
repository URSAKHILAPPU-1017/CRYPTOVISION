import { Download, KeyRound, ShieldAlert, Trash2 } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { AnalyticsHeader } from './shared'
import { useAuth } from '../context/AuthContext'
import {
  api,
  changePassword,
  checkUsernameAvailability,
  deleteAccount,
  exportAccountJson,
  extractErrorMessage,
  fetchAuditLogs,
  fetchCountries,
  fetchSessions,
  fetchSupportedCurrencies,
  revokeOtherSessions,
  sendEmailOtp,
  updateProfile,
  updateUserPreferences,
  verifyEmailOtp,
} from '../lib/api'
import { formatDateTime } from '../lib/format'
import type { CountryOption } from '../types'

type Tab = 'profile' | 'account' | 'security' | 'currency' | 'notifications'

export function SettingsPage() {
  const { user, refreshUser, signOut, theme, setTheme } = useAuth()
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const initialTab = (searchParams.get('tab') as Tab) || 'profile'
  const [tab, setTab] = useState<Tab>(initialTab)

  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')

  const [countries, setCountries] = useState<CountryOption[]>([])
  const [currencies, setCurrencies] = useState<any[]>([])
  const [sessions, setSessions] = useState<any[]>([])
  const [auditLogs, setAuditLogs] = useState<any[]>([])

  const [profileForm, setProfileForm] = useState({
    full_name: user?.full_name || '',
    username: user?.username || '',
    country: user?.country || 'IN',
    currency: user?.currency || 'USD',
    avatar_url: user?.avatar_url || '',
  })
  const [unameMsg, setUnameMsg] = useState('')

  const [emailForm, setEmailForm] = useState({ new_email: '', current_password: '', code: '', attempt_id: '' })

  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', confirm_password: '', revoke_other_sessions: true })
  const [delForm, setDelForm] = useState({ password: '', confirmation: '' })

  const [prefs, setPrefs] = useState({
    number_format: user?.preferences?.number_format || 'standard',
    privacy_hide_balances: Boolean(user?.preferences?.privacy_hide_balances),
    email_alerts: user?.preferences?.email_alerts ?? true,
    price_alerts: user?.preferences?.price_alerts ?? true,
    market_alerts: user?.preferences?.market_alerts ?? true,
    security_alerts: user?.preferences?.security_alerts ?? true,
    news_alerts: user?.preferences?.news_alerts ?? false,
  })

  useEffect(() => {
    const t = searchParams.get('tab') as Tab | null
    if (t && ['profile', 'account', 'security', 'currency', 'notifications'].includes(t)) {
      setTab(t)
    }
  }, [searchParams])

  useEffect(() => {
    if (user) {
      setProfileForm({
        full_name: user.full_name,
        username: user.username,
        country: user.country,
        currency: user.currency,
        avatar_url: user.avatar_url || '',
      })
      if (user.preferences) {
        setPrefs({
          number_format: user.preferences.number_format,
          privacy_hide_balances: user.preferences.privacy_hide_balances,
          email_alerts: user.preferences.email_alerts,
          price_alerts: user.preferences.price_alerts,
          market_alerts: user.preferences.market_alerts,
          security_alerts: user.preferences.security_alerts,
          news_alerts: user.preferences.news_alerts,
        })
      }
    }
  }, [user])

  const loadSecurityData = useCallback(() => {
    fetchSessions().then(setSessions).catch(() => {})
    fetchAuditLogs().then(setAuditLogs).catch(() => {})
  }, [])

  useEffect(() => {
    fetchCountries().then(setCountries).catch(() => {})
    fetchSupportedCurrencies().then((res) => setCurrencies(res.currencies || [])).catch(() => {})
    loadSecurityData()
  }, [loadSecurityData])

  function selectTab(next: Tab) {
    setTab(next)
    setSearchParams({ tab: next })
    setMsg('')
    setErr('')
  }

  async function saveProfile(e: FormEvent) {
    e.preventDefault()
    setErr('')
    setMsg('')
    try {
      await updateProfile(profileForm)
      await refreshUser()
      setMsg('Profile updated.')
    } catch (error) {
      setErr(extractErrorMessage(error, 'Failed to update profile.'))
    }
  }

  async function savePreferences(next: Partial<typeof prefs>) {
    setErr('')
    setMsg('')
    const merged = { ...prefs, ...next }
    setPrefs(merged)
    try {
      await updateUserPreferences(merged)
      await refreshUser()
      setMsg('Preferences saved.')
    } catch (error) {
      setErr(extractErrorMessage(error, 'Could not save preferences.'))
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault()
    setErr('')
    setMsg('')
    try {
      const res = await changePassword(pwForm)
      setPwForm({ current_password: '', new_password: '', confirm_password: '', revoke_other_sessions: true })
      setMsg(res.message)
      loadSecurityData()
    } catch (error) {
      setErr(extractErrorMessage(error, 'Password change failed.'))
    }
  }

  async function handleExport() {
    const data = await exportAccountJson()
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `cryptovision_${user?.username}_export.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  async function handleDelete(e: FormEvent) {
    e.preventDefault()
    if (delForm.confirmation !== 'DELETE') {
      setErr('Type DELETE in uppercase to confirm account deletion.')
      return
    }
    try {
      await deleteAccount(delForm.password)
      await signOut()
      navigate('/', { replace: true })
    } catch (error) {
      setErr(extractErrorMessage(error, 'Account deletion failed.'))
    }
  }

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="SETTINGS / PREFERENCES & SECURITY"
        title="Account & Workspace Settings"
        description="Manage your verified identity, active sessions, currency preferences, appearance, and notifications."
      />

      <div className="portfolio-tabs">
        {(['profile', 'currency', 'security', 'notifications', 'account'] as const).map((t) => (
          <button key={t} type="button" className={`portfolio-tab ${tab === t ? 'active' : ''}`} onClick={() => selectTab(t)}>
            {t.toUpperCase()}
          </button>
        ))}
      </div>

      {err && <div className="form-alert error">{err}</div>}
      {msg && <div className="form-alert success">{msg}</div>}

      {tab === 'profile' && (
        <div className="dashboard-grid">
          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">IDENTITY</span><h3>Profile Details</h3></div></div>
            <form onSubmit={saveProfile} className="modal-form">
              <label>Permanent User UUID (read-only)<input readOnly value={user?.id || ''} /></label>
              <label>Full name<input required value={profileForm.full_name} onChange={(e) => setProfileForm((f) => ({ ...f, full_name: e.target.value }))} /></label>
              <label>
                Username
                <input
                  required
                  value={profileForm.username}
                  onChange={(e) => {
                    const val = e.target.value
                    setProfileForm((f) => ({ ...f, username: val }))
                    if (val.length >= 3 && val !== user?.username) {
                      checkUsernameAvailability(val).then((r) => setUnameMsg(r.available ? 'Available' : r.reason || 'Taken')).catch(() => {})
                    } else {
                      setUnameMsg('')
                    }
                  }}
                />
                {unameMsg && <small className="muted-copy">{unameMsg}</small>}
              </label>
              <label>Country
                <select value={profileForm.country} onChange={(e) => setProfileForm((f) => ({ ...f, country: e.target.value }))}>
                  {countries.map((c) => <option key={c.code} value={c.code}>{c.name}</option>)}
                </select>
              </label>
              <label>Avatar image URL (optional)<input value={profileForm.avatar_url} onChange={(e) => setProfileForm((f) => ({ ...f, avatar_url: e.target.value }))} placeholder="https://..." /></label>
              <button type="submit" className="button button-small">Save Profile</button>
            </form>
          </section>

          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">VERIFIED CONTACT</span><h3>Email & Mobile Number</h3></div></div>
            <div className="risk-metrics">
              <div className="risk-metric">
                <span><b>Registered Email</b><small>{user?.email}</small></span>
                <span className={`source-badge ${user?.email_verified ? 'success' : 'warning'}`}>{user?.email_verified ? 'Verified' : 'Unverified'}</span>
              </div>
              <div className="risk-metric">
                <span><b>Mobile Phone (Optional)</b><small>{user?.phone || 'Not linked (SMS verification planned for future version)'}</small></span>
                <span className="source-badge neutral">{user?.phone_verified ? 'Verified' : 'Optional'}</span>
              </div>
            </div>
            <div className="modal-form">
              <span className="eyebrow">CHANGE EMAIL ADDRESS (REQUIRES EMAIL OTP)</span>
              <input type="email" value={emailForm.new_email} onChange={(e) => setEmailForm((p) => ({ ...p, new_email: e.target.value }))} placeholder="new@domain.com" />
              <input type="password" value={emailForm.current_password} onChange={(e) => setEmailForm((p) => ({ ...p, current_password: e.target.value }))} placeholder="Current password" />
              <div className="otp-actions">
                <button
                  type="button"
                  className="button button-quiet button-small"
                  onClick={async () => {
                    setErr(''); setMsg('')
                    try {
                      const res = await sendEmailOtp({ email: emailForm.new_email, purpose: 'change_email' })
                      setEmailForm((p) => ({ ...p, attempt_id: res.attempt_id }))
                      setMsg(res.message)
                    } catch (e) { setErr(extractErrorMessage(e)) }
                  }}
                >
                  Send Email OTP
                </button>
                {emailForm.attempt_id && (
                  <div className="otp-verify-inline">
                    <input value={emailForm.code} onChange={(e) => setEmailForm((p) => ({ ...p, code: e.target.value }))} placeholder="6-digit OTP" maxLength={6} />
                    <button
                      type="button"
                      className="button button-small"
                      onClick={async () => {
                        setErr(''); setMsg('')
                        try {
                          const v = await verifyEmailOtp({ attempt_id: emailForm.attempt_id, email: emailForm.new_email, code: emailForm.code, purpose: 'change_email' })
                          await api.post('/users/me/email', {
                            new_email: emailForm.new_email,
                            current_password: emailForm.current_password,
                            attempt_id: v.attempt_id,
                            verification_proof: v.verification_proof,
                          })
                          await refreshUser()
                          setEmailForm({ new_email: '', current_password: '', code: '', attempt_id: '' })
                          setMsg('Email address updated.')
                        } catch (e) { setErr(extractErrorMessage(e)) }
                      }}
                    >
                      Verify & Save
                    </button>
                  </div>
                )}
              </div>
            </div>
          </section>
        </div>
      )}

      {tab === 'currency' && (
        <div className="dashboard-grid">
          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">DISPLAY CURRENCY & APPEARANCE</span><h3>Localization</h3></div></div>
            <form onSubmit={saveProfile} className="modal-form">
              <label>
                Preferred Display Currency
                <select value={profileForm.currency} onChange={(e) => setProfileForm((f) => ({ ...f, currency: e.target.value }))}>
                  {currencies.map((c) => (
                    <option key={c.code} value={c.code}>{c.code} — {c.name} ({c.symbol})</option>
                  ))}
                </select>
              </label>
              <button type="submit" className="button button-small">Save Currency Preference</button>
            </form>
            <div className="modal-form" style={{ marginTop: 20 }}>
              <label>
                Theme
                <select value={theme} onChange={(e) => setTheme(e.target.value as any)}>
                  <option value="dark">Dark (Observatory)</option>
                  <option value="light">Light</option>
                  <option value="system">System Default</option>
                </select>
              </label>
              <label>
                Number Formatting
                <select value={prefs.number_format} onChange={(e) => savePreferences({ number_format: e.target.value as any })}>
                  <option value="standard">Standard ($128,420.80)</option>
                  <option value="compact">Compact ($128.4K)</option>
                </select>
              </label>
              <label className="checkbox">
                <input type="checkbox" checked={prefs.privacy_hide_balances} onChange={(e) => savePreferences({ privacy_hide_balances: e.target.checked })} />
                <span>Hide portfolio balances in workspace</span>
              </label>
            </div>
          </section>

          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">EXCHANGE RATES</span><h3>Live FX Table (Base: USD)</h3></div></div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Currency</th><th>Rate vs USD</th><th>Status</th><th>Updated</th></tr></thead>
                <tbody>
                  {currencies.map((c) => (
                    <tr key={c.code}>
                      <td><b>{c.code}</b> <small>{c.name}</small></td>
                      <td className="mono">{c.rate_from_usd ?? '—'}</td>
                      <td>{c.status}</td>
                      <td>{formatDateTime(c.fetched_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {tab === 'security' && (
        <div className="dashboard-grid">
          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">PASSWORD</span><h3>Change Password</h3></div><KeyRound size={16} /></div>
            <form onSubmit={handleChangePassword} className="modal-form">
              <label>Current password<input required type="password" value={pwForm.current_password} onChange={(e) => setPwForm((p) => ({ ...p, current_password: e.target.value }))} /></label>
              <label>New password<input required minLength={12} type="password" value={pwForm.new_password} onChange={(e) => setPwForm((p) => ({ ...p, new_password: e.target.value }))} /></label>
              <label>Confirm new password<input required minLength={12} type="password" value={pwForm.confirm_password} onChange={(e) => setPwForm((p) => ({ ...p, confirm_password: e.target.value }))} /></label>
              <label className="checkbox">
                <input type="checkbox" checked={pwForm.revoke_other_sessions} onChange={(e) => setPwForm((p) => ({ ...p, revoke_other_sessions: e.target.checked }))} />
                <span>Sign out all other active sessions</span>
              </label>
              <button type="submit" className="button button-small">Update Password</button>
            </form>
          </section>

          <section className="panel table-panel">
            <div className="panel-header">
              <div><span className="eyebrow">SESSIONS</span><h3>Active Sessions ({sessions.length})</h3></div>
              <button
                type="button"
                className="button button-quiet button-small"
                onClick={async () => {
                  const res = await revokeOtherSessions()
                  setMsg(`Signed out ${res.revoked_count} other session(s).`)
                  loadSecurityData()
                }}
              >
                Logout Other Sessions
              </button>
            </div>
            <div className="asset-list">
              {sessions.map((s) => (
                <div className="asset-row" key={s.id}>
                  <span className="asset-name">
                    <b>{s.is_current ? 'Current Device' : 'Active Session'} · {s.ip_address || 'Unknown IP'}</b>
                    <small>{(s.user_agent || 'Browser').slice(0, 60)} · Started {formatDateTime(s.created_at)}</small>
                  </span>
                </div>
              ))}
            </div>
            <div className="mini-news">
              <span className="eyebrow">RECENT SECURITY LOG</span>
              {auditLogs.slice(0, 5).map((log) => (
                <div className="mini-news-item" key={log.id}>
                  <span>{log.event}</span>
                  <small>{formatDateTime(log.created_at)} · {log.ip_address || '—'}</small>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}

      {tab === 'notifications' && (
        <section className="panel table-panel">
          <div className="panel-header"><div><span className="eyebrow">ALERT CHANNELS</span><h3>Notification Preferences</h3></div></div>
          <div className="modal-form">
            {([
              ['price_alerts', 'Price threshold & % movement alerts'],
              ['market_alerts', 'Market volatility & anomaly alerts'],
              ['security_alerts', 'Security & session sign-in notifications'],
              ['email_alerts', 'Email alert delivery (when email provider configured)'],
              ['news_alerts', 'Major market news digest alerts'],
            ] as const).map(([key, label]) => (
              <label key={key} className="checkbox">
                <input
                  type="checkbox"
                  checked={prefs[key]}
                  onChange={(e) => savePreferences({ [key]: e.target.checked })}
                />
                <span>{label}</span>
              </label>
            ))}
          </div>
        </section>
      )}

      {tab === 'account' && (
        <div className="dashboard-grid">
          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">ACCOUNT DATA</span><h3>Status & Export</h3></div></div>
            <div className="risk-metrics">
              <div className="risk-metric"><span><b>Account Created</b><small>UTC timestamp</small></span><span>{formatDateTime(user?.created_at)}</span></div>
              <div className="risk-metric"><span><b>Account Status</b><small>Verified identity</small></span><span className="positive">ACTIVE</span></div>
            </div>
            <button type="button" className="button button-quiet button-small" onClick={handleExport}>
              <Download size={14} /> Export Account Data (JSON)
            </button>
          </section>

          <section className="panel table-panel">
            <div className="panel-header"><div><span className="eyebrow">DANGER ZONE</span><h3>Delete Account</h3></div><ShieldAlert size={16} color="#EF4444" /></div>
            <p className="muted-copy">Permanently deletes your user profile, portfolios, transactions, alerts, and session history.</p>
            <form onSubmit={handleDelete} className="modal-form">
              <label>Current password<input required type="password" value={delForm.password} onChange={(e) => setDelForm((d) => ({ ...d, password: e.target.value }))} /></label>
              <label>Type DELETE to confirm<input required value={delForm.confirmation} onChange={(e) => setDelForm((d) => ({ ...d, confirmation: e.target.value }))} placeholder="DELETE" /></label>
              <button type="submit" className="button button-danger button-small"><Trash2 size={14} /> Permanently Delete Account</button>
            </form>
          </section>
        </div>
      )}
    </div>
  )
}
