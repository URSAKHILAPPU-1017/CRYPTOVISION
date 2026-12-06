import { Bot, LockKeyhole, Send, Sparkles, Trash2 } from 'lucide-react'
import { FormEvent, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { useAuth } from '../context/AuthContext'
import { askAssistant, clearAssistantHistory, extractErrorMessage, fetchAssistantHistory } from '../lib/api'

const PROMPTS = [
  'What is my current portfolio allocation and performance?',
  'Analyze my portfolio risk, volatility, and drawdown.',
  'Should I optimize my weights for maximum Sharpe ratio?',
  'Summarize recent crypto market prices and news sentiment.',
]

interface ChatTurn {
  id?: string
  question: string
  answer: string
  mode: string
  tools_used: string[]
  disclaimer: string
  created_at?: string
}

export function AssistantPage() {
  const { activePortfolioId } = useAuth()
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [history, setHistory] = useState<ChatTurn[]>([])

  useEffect(() => {
    let cancelled = false
    fetchAssistantHistory()
      .then((rows) => {
        if (!cancelled && Array.isArray(rows)) setHistory(rows)
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  async function sendQuestion(text: string) {
    const q = text.trim()
    if (!q) return
    setBusy(true)
    setError('')
    try {
      const res = await askAssistant(q, activePortfolioId)
      setHistory((prev) => [{ question: q, ...res }, ...prev])
      setQuestion('')
    } catch (err) {
      setError(extractErrorMessage(err, 'Assistant request failed.'))
    } finally {
      setBusy(false)
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    sendQuestion(question)
  }

  async function handleClear() {
    setError('')
    try {
      await clearAssistantHistory()
      setHistory([])
    } catch (err) {
      setError(extractErrorMessage(err, 'Could not clear history.'))
    }
  }

  return (
    <div className="page-stack assistant-page">
      <AnalyticsHeader
        eyebrow="AI FINANCIAL ASSISTANT / GUARDED TOOLS"
        title="Ask Crypto Vision Intelligence"
        description="Answers are grounded exclusively in your user-scoped backend tools — never unrestricted SQL or cross-user data."
        action={
          <div className="header-actions">
            <span className="ai-status"><span className="status-pulse" /> User-scoped tools active</span>
            {history.length > 0 && (
              <button type="button" className="btn-ghost" onClick={handleClear}>
                <Trash2 size={14} /> Clear History
              </button>
            )}
          </div>
        }
      />

      {error && <div className="form-alert error">{error}</div>}

      <section className="assistant-panel panel">
        <div className="assistant-intro">
          <div className="assistant-orb"><Bot size={25} /></div>
          <span className="eyebrow">CRYPTO VISION AI</span>
          <h2>Receipts over guesswork.</h2>
          <p>Ask about your portfolio allocation, P&L, risk exposure, optimization targets, CoinGecko prices, news sentiment, or experimental forecasts.</p>
          <div className="assistant-guard"><LockKeyhole size={14} /><span>Controlled backend tools · no arbitrary SQL · user-ID isolated</span></div>
        </div>

        <div className="prompt-grid">
          {PROMPTS.map((p) => (
            <button key={p} type="button" className="suggested-prompt" disabled={busy} onClick={() => sendQuestion(p)}>
              {p}
              <Sparkles size={14} />
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="assistant-input">
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask about your portfolio, risk, optimization, or market trends…"
          />
          <button type="submit" disabled={busy} aria-label="Send question"><Send size={16} /></button>
        </form>
      </section>

      {history.map((turn, idx) => (
        <section key={turn.id || idx} className="panel assistant-answer-card">
          <div className="panel-header">
            <div><span className="eyebrow">QUERY</span><h4>{turn.question}</h4></div>
            <span className="source-badge success">{turn.mode}</span>
          </div>
          <div className="assistant-answer-body">{turn.answer}</div>
          <div className="table-footer">
            <span>Tools used: {turn.tools_used.length > 0 ? turn.tools_used.join(', ') : 'general'}</span>
            <span>{turn.disclaimer}</span>
          </div>
        </section>
      ))}
    </div>
  )
}
