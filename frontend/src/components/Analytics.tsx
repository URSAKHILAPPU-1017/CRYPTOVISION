import type { ReactNode } from 'react'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ArrowDownRight, ArrowUpRight, Info, ShieldCheck } from 'lucide-react'
import { formatMoney, formatPercent } from '../lib/format'

export function MetricCard({
  label,
  value,
  delta,
  detail,
  accent = 'violet',
  icon: Icon,
}: {
  label: string
  value: string
  delta?: number
  detail?: string
  accent?: 'violet' | 'green' | 'blue' | 'gold'
  icon?: typeof Info
}) {
  return (
    <article className={`metric-card accent-${accent}`}>
      <div className="metric-top">
        <span className="eyebrow">{label}</span>
        {Icon && <span className="metric-icon"><Icon size={15} /></span>}
      </div>
      <strong>{value}</strong>
      {delta !== undefined && (
        <span className={`metric-delta ${delta >= 0 ? 'positive' : 'negative'}`}>
          {delta >= 0 ? <ArrowUpRight size={13} /> : <ArrowDownRight size={13} />}
          {formatPercent(delta)}
          <small>{detail ?? 'vs previous period'}</small>
        </span>
      )}
      {delta === undefined && detail && <span className="metric-detail">{detail}</span>}
    </article>
  )
}

export function PerformanceChart({
  data,
  currency = 'USD',
  compact = false,
}: {
  data: Array<{ label: string; value: number; benchmark?: number | null }>
  currency?: string
  compact?: boolean
}) {
  return (
    <div className={`performance-chart ${compact ? 'compact' : ''}`}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={data} margin={{ top: 8, right: 8, left: -10, bottom: 0 }}>
          <defs>
            <linearGradient id="violetFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor="#8B5CF6" stopOpacity={0.36} />
              <stop offset="100%" stopColor="#8B5CF6" stopOpacity={0} />
            </linearGradient>
          </defs>
          <CartesianGrid stroke="#293247" strokeDasharray="3 5" vertical={false} opacity={0.45} />
          <XAxis dataKey="label" axisLine={false} tickLine={false} tick={{ fill: '#64748B', fontSize: 10, fontFamily: 'DM Mono' }} hide={compact} />
          <YAxis
            axisLine={false}
            tickLine={false}
            tick={{ fill: '#64748B', fontSize: 10, fontFamily: 'DM Mono' }}
            tickFormatter={(value) => formatMoney(Number(value), currency, true)}
            hide={compact}
          />
          <Tooltip
            contentStyle={{ background: '#151B2A', border: '1px solid #293247', borderRadius: 12, fontFamily: 'DM Mono', fontSize: 11 }}
            labelStyle={{ color: '#94A3B8' }}
            formatter={(value: number, name: string) => [formatMoney(value, currency), name === 'benchmark' ? 'BTC Benchmark' : 'Portfolio']}
          />
          <Area type="monotone" dataKey="value" stroke="#A78BFA" strokeWidth={2.5} fill="url(#violetFill)" activeDot={{ r: 5, fill: '#EAB308', stroke: '#080A12', strokeWidth: 3 }} />
          {!compact && data.some((d) => d.benchmark !== undefined && d.benchmark !== null) && (
            <Area type="monotone" dataKey="benchmark" stroke="#64748B" strokeWidth={1.5} strokeDasharray="4 4" fill="none" />
          )}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

export function SourceBadge({
  children,
  tone = 'neutral',
}: {
  children: ReactNode
  tone?: 'neutral' | 'warning' | 'success'
}) {
  return (
    <span className={`source-badge ${tone}`}>
      <span className="source-dot" />
      {children}
    </span>
  )
}

export function RiskGauge({ score, label = 'Composite exposure' }: { score: number; label?: string }) {
  const clamped = Math.max(0, Math.min(100, score))
  const dash = `${clamped} ${100 - clamped}`
  return (
    <div className="risk-gauge">
      <div className="gauge-ring" style={{ ['--dash' as string]: dash }}>
        <div>
          <strong>{clamped}</strong>
          <span>/100</span>
        </div>
      </div>
      <div>
        <b>{label}</b>
        <small><ShieldCheck size={13} /> Calculated from volatility, drawdown & concentration</small>
      </div>
    </div>
  )
}
