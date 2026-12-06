import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, ArrowRight, CheckCircle2, CircleDollarSign, Eye, EyeOff, LockKeyhole, Mail, ShieldAlert, X } from 'lucide-react'
import { FormEvent, useEffect, useState } from 'react'
import {
  checkUsernameAvailability,
  extractErrorMessage,
  fetchCountries,
  fetchEmailStatus,
  sendEmailOtp,
  verifyEmailOtp,
} from '../lib/api'
import { useAuth } from '../context/AuthContext'
import type { CountryOption } from '../types'

const FALLBACK_COUNTRIES: CountryOption[] = [
  { code: 'IN', name: 'India', dial_code: '+91', currency: 'INR', currency_symbol: '₹' },
  { code: 'US', name: 'United States', dial_code: '+1', currency: 'USD', currency_symbol: '$' },
  { code: 'GB', name: 'United Kingdom', dial_code: '+44', currency: 'GBP', currency_symbol: '£' },
  { code: 'DE', name: 'Germany', dial_code: '+49', currency: 'EUR', currency_symbol: '€' },
  { code: 'JP', name: 'Japan', dial_code: '+81', currency: 'JPY', currency_symbol: '¥' },
  { code: 'AE', name: 'United Arab Emirates', dial_code: '+971', currency: 'AED', currency_symbol: 'د.إ' },
  { code: 'CA', name: 'Canada', dial_code: '+1', currency: 'CAD', currency_symbol: 'CA$' },
  { code: 'AU', name: 'Australia', dial_code: '+61', currency: 'AUD', currency_symbol: 'A$' },
  { code: 'SG', name: 'Singapore', dial_code: '+65', currency: 'SGD', currency_symbol: 'S$' },
]

export function SignUpPage() {
  const navigate = useNavigate()
  const { signUp } = useAuth()

  const [countries, setCountries] = useState<CountryOption[]>(FALLBACK_COUNTRIES)
  const [emailStatus, setEmailStatus] = useState<{ configured: boolean; message: string } | null>(null)
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [otpMessage, setOtpMessage] = useState('')
  const [legalModal, setLegalModal] = useState<'privacy' | 'terms' | null>(null)

  const [step, setStep] = useState<'details' | 'otp'>('details')

  const [form, setForm] = useState({
    full_name: '',
    email: '',
    country: 'IN',
    username: '',
    password: '',
    confirm_password: '',
    agree_to_terms: false,
  })

  const [usernameStatus, setUsernameStatus] = useState<{
    checked: boolean
    available: boolean
    reason?: string
    suggestions: string[]
  }>({ checked: false, available: false, suggestions: [] })

  const [otpCode, setOtpCode] = useState('')
  const [attemptId, setAttemptId] = useState('')
  const [cooldown, setCooldown] = useState(0)
  const [expiresIn, setExpiresIn] = useState(0)

  useEffect(() => {
    fetchCountries().then(setCountries).catch(() => {})
    fetchEmailStatus().then(setEmailStatus).catch(() => {})
  }, [])

  useEffect(() => {
    if (cooldown <= 0 && expiresIn <= 0) return
    const timer = window.setInterval(() => {
      setCooldown((c) => Math.max(0, c - 1))
      setExpiresIn((s) => Math.max(0, s - 1))
    }, 1000)
    return () => window.clearInterval(timer)
  }, [cooldown, expiresIn])

  useEffect(() => {
    const trimmed = form.username.trim()
    if (trimmed.length < 3) {
      setUsernameStatus({ checked: false, available: false, suggestions: [] })
      return
    }
    const timer = window.setTimeout(() => {
      checkUsernameAvailability(trimmed, form.full_name)
        .then((res) => setUsernameStatus({ checked: true, available: res.available, reason: res.reason, suggestions: res.suggestions }))
        .catch(() => {})
    }, 350)
    return () => window.clearTimeout(timer)
  }, [form.username, form.full_name])

  const update = (key: keyof typeof form, value: string | boolean) => {
    setForm((cur) => ({ ...cur, [key]: value }))
    if (key === 'email') {
      setAttemptId('')
      setOtpMessage('')
    }
  }

  function validatePasswordClient(pw: string): string | null {
    if (pw.length < 12) return 'Password must be at least 12 characters long.'
    if (!/[A-Z]/.test(pw) || !/[a-z]/.test(pw) || !/\d/.test(pw) || !/[^A-Za-z0-9]/.test(pw)) {
      return 'Password must include uppercase, lowercase, number, and special character.'
    }
    return null
  }

  async function handleSendOtp(event?: FormEvent) {
    if (event) event.preventDefault()
    setError('')
    setOtpMessage('')

    const pwErr = validatePasswordClient(form.password)
    if (pwErr) {
      setError(pwErr)
      return
    }
    if (form.password !== form.confirm_password) {
      setError('Passwords do not match.')
      return
    }
    if (!form.agree_to_terms) {
      setError('You must accept the Terms and Privacy Policy to create an account.')
      return
    }
    if (usernameStatus.checked && !usernameStatus.available) {
      setError(usernameStatus.reason || 'Please choose an available username.')
      return
    }

    setBusy(true)
    try {
      const res = await sendEmailOtp({
        email: form.email,
        full_name: form.full_name,
        username: form.username,
        purpose: 'register',
        attempt_id: attemptId || undefined,
      })
      setAttemptId(res.attempt_id)
      setCooldown(res.resend_cooldown_seconds)
      setExpiresIn(res.expires_in_seconds)
      setOtpCode('')
      setOtpMessage(res.message)
      setStep('otp')
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not send email verification code.'))
    } finally {
      setBusy(false)
    }
  }

  async function handleVerifyAndCreate(event: FormEvent) {
    event.preventDefault()
    setError('')
    const cleanCode = otpCode.replace(/\D/g, '')
    if (cleanCode.length !== 6) {
      setError('Enter the 6-digit verification code sent to your email address.')
      return
    }

    setBusy(true)
    try {
      const verified = await verifyEmailOtp({
        attempt_id: attemptId,
        email: form.email,
        code: cleanCode,
        purpose: 'register',
      })
      await signUp({
        ...form,
        attempt_id: verified.attempt_id,
        verification_proof: verified.verification_proof,
      })
      navigate('/app', { replace: true })
    } catch (err) {
      setError(extractErrorMessage(err, 'Verification or account creation failed.'))
    } finally {
      setBusy(false)
    }
  }

  const selectedCountry = countries.find((c) => c.code === form.country)

  return (
    <div className="auth-page">
      <Link to="/" className="auth-back"><ArrowLeft size={15} /> Back to landing</Link>
      <div className="auth-card register-card">
        <div className="auth-logo">
          <span className="brand-mark"><CircleDollarSign size={16} /></span>
          <span><b>CRYPTO</b><b>VISION</b></span>
        </div>
        <span className="eyebrow">CREATE SECURE ACCOUNT</span>
        <h1>{step === 'details' ? <>Start with<br /><em>verified email.</em></> : <>Enter your<br /><em>6-digit code.</em></>}</h1>
        <p>
          {step === 'details'
            ? 'Verify your email address with a 6-digit code. Your account is created and signed in immediately upon verification.'
            : `We sent a 6-digit verification code to ${form.email}. It expires in 5 minutes.`}
        </p>

        {emailStatus && !emailStatus.configured && (
          <div className="form-alert warning">
            <ShieldAlert size={15} />
            <span>{emailStatus.message}</span>
          </div>
        )}

        {error && (
          <div className="form-alert error">
            <span>{error}</span>
            {error.includes('sign in instead') && <Link to="/login" className="inline-link">Go to Login</Link>}
          </div>
        )}

        {otpMessage && !error && (
          <div className="form-alert success">{otpMessage}</div>
        )}

        {step === 'details' ? (
          <form onSubmit={handleSendOtp}>
            <label>
              Full Name
              <input required minLength={2} value={form.full_name} onChange={(e) => update('full_name', e.target.value)} placeholder="Akhil Appu" />
            </label>

            <div className="form-row">
              <label>
                Email Address
                <input required type="email" value={form.email} onChange={(e) => update('email', e.target.value)} placeholder="you@domain.com" />
              </label>
              <label>
                Country {selectedCountry ? `(${selectedCountry.currency})` : ''}
                <select value={form.country} onChange={(e) => update('country', e.target.value)}>
                  {countries.map((c) => (
                    <option key={c.code} value={c.code}>{c.name} ({c.currency})</option>
                  ))}
                </select>
              </label>
            </div>

            <label>
              Username
              <input
                required
                minLength={3}
                maxLength={32}
                pattern="[A-Za-z0-9_]+"
                value={form.username}
                onChange={(e) => update('username', e.target.value)}
                placeholder="akhil_appu"
              />
            </label>
            {usernameStatus.checked && (
              <div className={`username-feedback ${usernameStatus.available ? 'ok' : 'bad'}`}>
                {usernameStatus.available ? 'Username is available.' : usernameStatus.reason}
                {!usernameStatus.available && usernameStatus.suggestions.length > 0 && (
                  <div className="username-suggestions">
                    <span>Suggestions:</span>
                    {usernameStatus.suggestions.map((sug) => (
                      <button key={sug} type="button" onClick={() => update('username', sug)}>{sug}</button>
                    ))}
                  </div>
                )}
              </div>
            )}

            <label>
              Password
              <div className="password-wrap">
                <input
                  required
                  minLength={12}
                  type={showPassword ? 'text' : 'password'}
                  value={form.password}
                  onChange={(e) => update('password', e.target.value)}
                  placeholder="12+ chars, upper, lower, number, symbol"
                />
                <button type="button" onClick={() => setShowPassword((v) => !v)} aria-label="Toggle password visibility">
                  {showPassword ? <EyeOff size={15} /> : <Eye size={15} />}
                </button>
              </div>
            </label>

            <label>
              Confirm Password
              <input
                required
                minLength={12}
                type={showPassword ? 'text' : 'password'}
                value={form.confirm_password}
                onChange={(e) => update('confirm_password', e.target.value)}
                placeholder="Re-enter password"
              />
            </label>

            <label className="checkbox terms">
              <input type="checkbox" checked={form.agree_to_terms} onChange={(e) => update('agree_to_terms', e.target.checked)} />
              <span>
                I agree to the{' '}
                <button type="button" className="text-link inline-btn" onClick={() => setLegalModal('terms')}>Terms</button>
                {' '}and{' '}
                <button type="button" className="text-link inline-btn" onClick={() => setLegalModal('privacy')}>Privacy Policy</button>.
              </span>
            </label>

            <button disabled={busy} className="button full-width" type="submit">
              <Mail size={15} /> {busy ? 'Sending Verification Code…' : 'Send Verification Code'} <ArrowRight size={16} />
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifyAndCreate}>
            <div className="otp-box">
              <div className="otp-box-head">
                <span><Mail size={14} /> Email Verification ({form.email})</span>
                <button type="button" className="text-link inline-btn" onClick={() => { setStep('details'); setError('') }}>
                  Edit details
                </button>
              </div>
              <label>
                6-Digit Verification Code
                <input
                  required
                  autoFocus
                  inputMode="numeric"
                  maxLength={6}
                  value={otpCode}
                  onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, '').slice(0, 6))}
                  placeholder="000000"
                />
              </label>
              <div className="otp-actions" style={{ marginTop: 12, justifyContent: 'space-between' }}>
                <button
                  type="button"
                  className="button button-quiet button-small"
                  disabled={busy || cooldown > 0}
                  onClick={() => handleSendOtp()}
                >
                  {cooldown > 0 ? `Resend code in ${cooldown}s` : 'Resend Verification Code'}
                </button>
                <span className="mono" style={{ fontSize: 11, color: expiresIn > 0 ? '#94A3B8' : '#FCA5A5' }}>
                  {expiresIn > 0
                    ? `Expires in ${String(Math.floor(expiresIn / 60)).padStart(2, '0')}:${String(expiresIn % 60).padStart(2, '0')}`
                    : 'Code expired — request a new code'}
                </span>
              </div>
            </div>

            <button disabled={busy || otpCode.length !== 6 || expiresIn <= 0} className="button full-width" type="submit" style={{ marginTop: 18 }}>
              <CheckCircle2 size={16} /> {busy ? 'Verifying & Creating Account…' : 'Verify & Create Account'}
            </button>
          </form>
        )}

        <div className="auth-note">
          <LockKeyhole size={14} /> Account creation completes only after real 6-digit email OTP verification. You will enter your dashboard automatically.
        </div>
        <div className="auth-footer">Already have an account? <Link to="/login">Sign in</Link></div>
      </div>

      <div className="auth-side">
        <span className="eyebrow">A private financial workspace</span>
        <blockquote>“Every investor deserves verified identity, accurate FIFO accounting, and honest risk analytics.”</blockquote>
        <span className="auth-side-meta">CRYPTO VISION / IDENTITY LAYER</span>
      </div>

      {legalModal && (
        <div className="modal-backdrop" onClick={() => setLegalModal(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>{legalModal === 'privacy' ? 'Privacy Policy' : 'Terms and Conditions'}</h3>
              <button type="button" className="icon-button" onClick={() => setLegalModal(null)}><X size={16} /></button>
            </div>
            <div className="legal-copy">
              <p>{legalModal === 'privacy'
                ? 'Crypto Vision stores your profile, verified email, and portfolio ledger securely in PostgreSQL. No third-party ad trackers are used.'
                : 'Crypto Vision provides analytics, FIFO tracking, and experimental ML estimates. Nothing constitutes financial advice.'}
              </p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
