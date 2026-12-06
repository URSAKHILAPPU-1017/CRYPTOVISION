import { Link } from 'react-router-dom'
import { ArrowRight, BarChart3, BrainCircuit, ChevronRight, CircleDollarSign, LockKeyhole, Menu, Shield, Sparkles, X } from 'lucide-react'
import { motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { fetchMarketOverview } from '../lib/api'
import { formatMoney, formatPercent } from '../lib/format'
import type { MarketCoin } from '../types'

export function LandingPage() {
  const [pulseCoins, setPulseCoins] = useState<MarketCoin[]>([])
  const [pulseStatus, setPulseStatus] = useState<string>('loading')
  const [legalModal, setLegalModal] = useState<'privacy' | 'terms' | null>(null)
  const [mobileNav, setMobileNav] = useState(false)

  useEffect(() => {
    let active = true
    fetchMarketOverview('USD')
      .then((data) => {
        if (!active) return
        setPulseCoins(data.coins.slice(0, 5))
        setPulseStatus(data.status)
      })
      .catch(() => {
        if (active) setPulseStatus('unavailable')
      })
    return () => {
      active = false
    }
  }, [])

  return (
    <div className="marketing-page">
      <header className="marketing-nav">
        <Link to="/" className="brand lockup">
          <span className="brand-mark"><CircleDollarSign size={17} /></span>
          <span><b>CRYPTO</b><b>VISION</b></span>
        </Link>
        <nav className={`marketing-links ${mobileNav ? 'is-open' : ''}`}>
          <a href="#signal" onClick={() => setMobileNav(false)}>The signal</a>
          <a href="#features" onClick={() => setMobileNav(false)}>Capabilities</a>
          <a href="#method" onClick={() => setMobileNav(false)}>Methodology</a>
        </nav>
        <div className="marketing-actions">
          <Link to="/login" className="text-link">Login</Link>
          <Link to="/signup" className="button button-small">Create Account <ArrowRight size={14} /></Link>
        </div>
        <button className="mobile-menu" onClick={() => setMobileNav((v) => !v)} aria-label="Toggle menu">
          {mobileNav ? <X size={19} /> : <Menu size={19} />}
        </button>
      </header>

      <main>
        <section className="hero-section">
          <div className="hero-grid" />
          <div className="hero-copy">
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }} className="eyebrow-line">
              <span className="live-indicator" /> SEE THE MARKET. UNDERSTAND THE RISK. INVEST WITH INTELLIGENCE.
            </motion.div>
            <motion.h1 initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.08, duration: 0.6 }}>
              See Beyond<br /><em>the Market.</em>
            </motion.h1>
            <motion.p initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.16, duration: 0.6 }}>
              Your crypto portfolio deserves more than a price tracker. Discover intelligent insights, advanced analytics and AI-powered financial intelligence in one powerful platform.
            </motion.p>
            <div className="hero-actions">
              <Link to="/signup" className="button">Create Account <ArrowRight size={16} /></Link>
              <a href="#features" className="button button-quiet">Discover Features <ChevronRight size={16} /></a>
            </div>
            <div className="hero-proof">
              <span><b>01</b><small>Verified email<br />OTP identity</small></span>
              <span><b>02</b><small>FIFO ledger<br />accounting</small></span>
              <span><b>03</b><small>Quantitative<br />risk & AI</small></span>
            </div>
          </div>

          <div className="hero-visual">
            <div className="signal-board">
              <div className="signal-board-top">
                <span className="eyebrow">PLATFORM PREVIEW</span>
                <span className={`source-badge ${pulseStatus === 'unavailable' ? 'warning' : 'success'}`}>
                  <span className="source-dot" /> {pulseStatus === 'unavailable' ? 'Market offline' : 'CoinGecko connected'}
                </span>
              </div>
              <div className="signal-board-title">
                <span className="signal-board-icon"><Sparkles size={17} /></span>
                <span><b>Crypto Vision Intelligence</b><small>Portfolio · Risk · Optimization · ML</small></span>
              </div>
              <div className="signal-board-metrics">
                {pulseCoins.slice(0, 3).map((coin) => (
                  <div className="signal-preview-row" key={coin.asset_id}>
                    <span><b>{coin.symbol}</b><small>{coin.name}</small></span>
                    <span className="mono">{formatMoney(coin.price, 'USD')}</span>
                    <span className={coin.change_24h_pct >= 0 ? 'positive mono' : 'negative mono'}>{formatPercent(coin.change_24h_pct)}</span>
                  </div>
                ))}
                {pulseCoins.length === 0 && (
                  <div className="signal-preview-empty">
                    {pulseStatus === 'loading' ? 'Connecting to CoinGecko market feed…' : 'Live market feed unavailable right now.'}
                  </div>
                )}
              </div>
              <div className="signal-board-grid">
                <div><small>COST BASIS</small><b>FIFO</b><span>Fee-aware lots</span></div>
                <div><small>AUTHENTICATION</small><b>Argon2id</b><span>Email OTP + HttpOnly</span></div>
              </div>
              <div className="board-footer"><LockKeyhole size={13} /> Private by design · zero third-party ad trackers</div>
            </div>
            <div className="visual-tag">
              <span className="tag-icon"><Shield size={14} /></span>
              <span><b>Enterprise FinTech architecture</b><small>FastAPI · PostgreSQL · React</small></span>
            </div>
          </div>
        </section>

        <section className="ticker-strip">
          <div className="ticker-label">
            <span className={`signal-dot ${pulseCoins.length > 0 ? 'green' : ''}`} /> LIVE MARKET PULSE
            <small>{pulseCoins.length > 0 ? 'CoinGecko verified' : pulseStatus}</small>
          </div>
          {pulseCoins.map((asset) => (
            <div className="ticker-item" key={asset.asset_id}>
              <span className="ticker-symbol">{asset.symbol}</span>
              <b>{formatMoney(asset.price, 'USD')}</b>
              <span className={asset.change_24h_pct >= 0 ? 'positive' : 'negative'}>{formatPercent(asset.change_24h_pct)}</span>
            </div>
          ))}
          {pulseCoins.length === 0 && (
            <span className="muted-copy">Market prices appear when backend provider responds.</span>
          )}
        </section>

        <section className="manifesto-section" id="signal">
          <div className="section-kicker">A calmer way to see the market <span>—</span> 02</div>
          <div className="manifesto-layout">
            <h2>Make every<br /><span>signal count.</span></h2>
            <div className="manifesto-copy">
              <p>Crypto Vision turns fragmented holdings, exchange CSVs, and volatile price feeds into one coherent financial workspace — built on strict FIFO accounting, empirical risk modeling, and verified data provenance.</p>
              <Link to="/signup" className="inline-link">Open your workspace <ArrowRight size={15} /></Link>
            </div>
          </div>
        </section>

        <section className="features-section" id="features">
          <div className="section-kicker">Core platform capabilities <span>—</span> 03</div>
          <div className="feature-grid">
            <Feature icon={BarChart3} number="01" title="Multi-portfolio FIFO ledger" text="Track buys, sells, transfers, and fees across multiple portfolios and local currencies without altering historical cost basis." />
            <Feature icon={Shield} number="02" title="Quantitative risk & optimizer" text="Measure Sharpe, Sortino, VaR, CVaR, drawdown, correlation heatmaps, stress shocks, and SLSQP efficient-frontier allocations." />
            <Feature icon={BrainCircuit} number="03" title="Audited AI & ML intelligence" text="Chronologically evaluated 1D/7D/30D price forecasts compared against naive baselines, plus tool-grounded Portfolio Doctor." />
          </div>
        </section>

        <section className="method-section" id="method">
          <div>
            <div className="section-kicker">Trust is architecture <span>—</span> 04</div>
            <h2>Clarity over<br /><span>confidence theater.</span></h2>
          </div>
          <div className="method-list">
            <div><b>Honest data provenance</b><span>Every market quote and FX rate carries its provider source, update timestamp, and stale-data status.</span></div>
            <div><b>Strict identity & isolation</b><span>One verified mobile number per account, permanent UUIDs, Argon2id hashing, and server-enforced ownership checks.</span></div>
            <div><b>Zero intrusive tracking</b><span>No advertising SDKs, tracking pixels, or hidden third-party analytics inside your financial workspace.</span></div>
          </div>
        </section>
      </main>

      <footer className="marketing-footer">
        <span>© 2026 Crypto Vision · See the Market. Understand the Risk. Invest with Intelligence.</span>
        <div className="footer-links">
          <button type="button" className="text-link" onClick={() => setLegalModal('privacy')}>Privacy Policy</button>
          <button type="button" className="text-link" onClick={() => setLegalModal('terms')}>Terms & Conditions</button>
          <Link to="/login" className="text-link">Login</Link>
        </div>
      </footer>

      {legalModal && (
        <div className="modal-backdrop" onClick={() => setLegalModal(null)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>{legalModal === 'privacy' ? 'Privacy Policy' : 'Terms and Conditions'}</h3>
              <button type="button" className="icon-button" onClick={() => setLegalModal(null)}><X size={16} /></button>
            </div>
            {legalModal === 'privacy' ? (
              <div className="legal-copy">
                <p>Crypto Vision collects only the identity, contact, and portfolio records you explicitly provide to operate your financial workspace.</p>
                <p>Passwords are hashed with Argon2id. Sessions use HttpOnly cookies with CSRF protection. We do not include third-party advertising SDKs or tracking pixels.</p>
                <p>You may export your complete account data as JSON or permanently delete your account and associated records from Account Settings at any time.</p>
              </div>
            ) : (
              <div className="legal-copy">
                <p>Crypto Vision provides portfolio accounting, historical risk analytics, and experimental machine-learning price estimates for informational purposes only.</p>
                <p>Nothing in Crypto Vision constitutes investment, tax, or legal advice, nor a guarantee of future cryptocurrency performance. You are solely responsible for your investment decisions.</p>
                <p>One verified mobile phone number may be associated with one Crypto Vision account.</p>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function Feature({ icon: Icon, number, title, text }: { icon: typeof BarChart3; number: string; title: string; text: string }) {
  return (
    <motion.article whileHover={{ y: -4 }} className="feature-card">
      <span className="feature-number">{number}</span>
      <span className="feature-icon"><Icon size={21} /></span>
      <h3>{title}</h3>
      <p>{text}</p>
      <span className="feature-line" />
    </motion.article>
  )
}
