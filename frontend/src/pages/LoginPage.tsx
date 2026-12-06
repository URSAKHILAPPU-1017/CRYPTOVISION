import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, CircleDollarSign, Eye, EyeOff, LockKeyhole, X } from 'lucide-react'
import { FormEvent, useState } from 'react'
import { extractErrorMessage, resetPasswordWithEmailOtp, sendEmailOtp, verifyEmailOtp } from '../lib/api'
import { useAuth } from '../context/AuthContext'

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { signIn } = useAuth()
  const redirectTarget = (location.state as { from?: string } | null)?.from || '/app'

  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ email: '', password: '', remember_me: false })

  const [resetOpen, setResetOpen] = useState(false)
  const [resetMsg, setResetMsg] = useState('')
  const [resetErr, setResetErr] = useState('')
  const [resetEmail, setResetEmail] = useState('')
  const [resetCode, setResetCode] = useState('')
  const [resetAttemptId, setResetAttemptId] = useState('')
  const [resetProof, setResetProof] = useState('')
  const [resetPassword, setResetPassword] = useState('')
  const [resetConfirm, setResetConfirm] = useState('')

  const update = (key: keyof typeof form, value: string | boolean) => setForm((cur) => ({ ...cur, [key]: value }))

  async function submit(event: FormEvent) {
    event.preventDefault()
    setError('')
    setBusy(true)
    try {
      await signIn(form)
      navigate(redirectTarget, { replace: true })
    } catch (err) {
      setError(extractErrorMessage(err, 'Sign in failed. Verify your registered email and password.'))
    } finally {
      setBusy(false)
    }
  }

  async function sendResetOtp() {
    setResetErr('')
    setResetMsg('')
    try {
      const res = await sendEmailOtp({ email: resetEmail, purpose: 'reset_password' })
      setResetAttemptId(res.attempt_id)
      setResetMsg(res.message)
    } catch (err) {
      setResetErr(extractErrorMessage(err, 'Unable to send email OTP.'))
    }
  }

  async function verifyResetOtp() {
    setResetErr('')
    try {
      const res = await verifyEmailOtp({
        attempt_id: resetAttemptId,
        email: resetEmail,
        code: resetCode,
        purpose: 'reset_password',
      })
      setResetProof(res.verification_proof)
      setResetMsg('Email verified. Enter your new password below.')
    } catch (err) {
      setResetErr(extractErrorMessage(err, 'Invalid verification code.'))
    }
  }

  async function submitPasswordReset(e: FormEvent) {
    e.preventDefault()
    setResetErr('')
    try {
      const res = await resetPasswordWithEmailOtp({
        email: resetEmail,
        attempt_id: resetAttemptId,
        verification_proof: resetProof,
        new_password: resetPassword,
        confirm_password: resetConfirm,
      })
      setResetMsg(res.message)
      setTimeout(() => setResetOpen(false), 1200)
    } catch (err) {
      setResetErr(extractErrorMessage(err, 'Password reset failed.'))
    }
  }

  return (
    <div className="auth-page">
      <Link to="/" className="auth-back"><ArrowLeft size={15} /> Back to landing</Link>
      <div className="auth-card">
        <div className="auth-logo">
          <span className="brand-mark"><CircleDollarSign size={16} /></span>
          <span><b>CRYPTO</b><b>VISION</b></span>
        </div>
        <span className="eyebrow">WORKSPACE ACCESS</span>
        <h1>Open your<br /><em>signal layer.</em></h1>
        <p>Sign in with your registered email address and password.</p>

        {error && <div className="form-alert error">{error}</div>}

        <form onSubmit={submit}>
          <label>
            Email address
            <input required type="email" value={form.email} onChange={(e) => update('email', e.target.value)} placeholder="you@domain.com" />
          </label>
          <label>
            Password
            <div className="password-wrap">
              <input
                required
                type={showPassword ? 'text' : 'password'}
                value={form.password}
                onChange={(e) => update('password', e.target.value)}
                placeholder="Your account password"
              />
              <button type="button" onClick={() => setShowPassword((v) => !v)} aria-label="Toggle password visibility">
                {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
              </button>
            </div>
          </label>
          <div className="form-meta">
            <label className="checkbox">
              <input type="checkbox" checked={form.remember_me} onChange={(e) => update('remember_me', e.target.checked)} />
              <span>Remember this device</span>
            </label>
            <button type="button" className="text-link inline-btn" onClick={() => setResetOpen(true)}>Forgot password?</button>
          </div>
          <button disabled={busy} className="button full-width" type="submit">
            {busy ? 'Authenticating…' : 'Sign in to Dashboard'} <ArrowRight size={16} />
          </button>
        </form>

        <div className="auth-note">
          <LockKeyhole size={14} /> Sessions are secured with Argon2id password verification, HttpOnly cookies, and refresh token rotation.
        </div>
        <div className="auth-footer">New to Crypto Vision? <Link to="/signup">Create an account</Link></div>
      </div>

      <div className="auth-side">
        <span className="eyebrow">A quieter view of the market</span>
        <blockquote>“The value is not in seeing more data. It is in knowing what deserves your attention.”</blockquote>
        <span className="auth-side-meta">CRYPTO VISION / 2026</span>
      </div>

      {resetOpen && (
        <div className="modal-backdrop" onClick={() => setResetOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Reset password via Email OTP</h3>
              <button type="button" className="icon-button" onClick={() => setResetOpen(false)}><X size={16} /></button>
            </div>
            {resetErr && <div className="form-alert error">{resetErr}</div>}
            {resetMsg && <div className="form-alert success">{resetMsg}</div>}
            <form onSubmit={submitPasswordReset} className="modal-form">
              <label>Registered email<input required type="email" value={resetEmail} onChange={(e) => setResetEmail(e.target.value)} /></label>
              {!resetProof && (
                <div className="otp-actions">
                  <button type="button" className="button button-quiet button-small" onClick={sendResetOtp}>Send Email Code</button>
                  {resetAttemptId && (
                    <div className="otp-verify-inline">
                      <input value={resetCode} onChange={(e) => setResetCode(e.target.value)} placeholder="6-digit code" maxLength={6} />
                      <button type="button" className="button button-small" onClick={verifyResetOtp}>Verify</button>
                    </div>
                  )}
                </div>
              )}
              {resetProof && (
                <>
                  <label>New password<input required minLength={12} type="password" value={resetPassword} onChange={(e) => setResetPassword(e.target.value)} /></label>
                  <label>Confirm new password<input required minLength={12} type="password" value={resetConfirm} onChange={(e) => setResetConfirm(e.target.value)} /></label>
                  <button type="submit" className="button full-width">Update Password</button>
                </>
              )}
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
