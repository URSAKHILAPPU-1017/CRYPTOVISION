import { ExternalLink, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { AnalyticsHeader } from './shared'
import { MetricCard, SourceBadge } from '../components/Analytics'
import { fetchNewsSentiment } from '../lib/api'
import { formatDateTime } from '../lib/format'

export function NewsPage() {
  const [data, setData] = useState<any>(null)
  const [filter, setFilter] = useState<'all' | 'positive' | 'neutral' | 'negative'>('all')
  const [busy, setBusy] = useState(false)

  const load = useCallback(async (refresh = false) => {
    setBusy(true)
    try {
      const res = await fetchNewsSentiment(refresh)
      setData(res)
    } finally {
      setBusy(false)
    }
  }, [])

  useEffect(() => {
    load(false)
  }, [load])

  const articles = (data?.articles || []).filter((a: any) => filter === 'all' || a.sentiment?.label === filter)

  return (
    <div className="page-stack">
      <AnalyticsHeader
        eyebrow="INTELLIGENCE / NEWS & SENTIMENT"
        title="Crypto News & Sentiment"
        description="Real-time market news headlines attributed to original sources with automated NLP sentiment scoring."
        action={
          <button type="button" className="button button-quiet button-small" disabled={busy} onClick={() => load(true)}>
            <RefreshCw size={14} className={busy ? 'spin' : ''} /> Refresh Feed
          </button>
        }
      />

      {data?.warning && <div className="preview-banner"><span>{data.warning}</span></div>}

      <div className="metrics-grid">
        <MetricCard label="Positive Articles" value={String(data?.summary?.positive ?? 0)} accent="green" />
        <MetricCard label="Neutral Articles" value={String(data?.summary?.neutral ?? 0)} accent="blue" />
        <MetricCard label="Negative Articles" value={String(data?.summary?.negative ?? 0)} accent="gold" />
        <MetricCard label="Average Sentiment" value={String(data?.summary?.avg_score ?? 0)} detail={`Source: ${data?.source || '—'} · ${formatDateTime(data?.fetched_at)}`} accent="violet" />
      </div>

      <section className="panel table-panel">
        <div className="panel-header">
          <div><span className="eyebrow">VERIFIED HEADLINES</span><h3>Article Feed</h3></div>
          <div className="segmented-control">
            {(['all', 'positive', 'neutral', 'negative'] as const).map((f) => (
              <button key={f} type="button" className={filter === f ? 'active' : ''} onClick={() => setFilter(f)}>
                {f.toUpperCase()}
              </button>
            ))}
          </div>
        </div>

        <div className="news-list">
          {articles.map((art: any) => (
            <article key={art.id} className="news-card">
              <div className="news-card-top">
                <SourceBadge tone={art.sentiment.label === 'positive' ? 'success' : art.sentiment.label === 'negative' ? 'warning' : 'neutral'}>
                  {art.sentiment.label.toUpperCase()} ({art.sentiment.score})
                </SourceBadge>
                <span className="eyebrow">{art.source} · {formatDateTime(art.published_at)}</span>
              </div>
              <h4>{art.title}</h4>
              <p>{art.summary}</p>
              <a href={art.url} target="_blank" rel="noreferrer" className="inline-link">Read original source <ExternalLink size={13} /></a>
            </article>
          ))}
          {articles.length === 0 && <div className="dropdown-empty">No articles available in this filter.</div>}
        </div>
      </section>
    </div>
  )
}
