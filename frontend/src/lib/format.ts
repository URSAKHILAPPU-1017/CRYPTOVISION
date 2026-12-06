const CURRENCY_LOCALES: Record<string, string> = {
  USD: 'en-US',
  INR: 'en-IN',
  GBP: 'en-GB',
  EUR: 'de-DE',
  JPY: 'ja-JP',
  AED: 'en-AE',
  CAD: 'en-CA',
  AUD: 'en-AU',
  SGD: 'en-SG',
  CHF: 'de-CH',
}

export function formatMoney(
  value: number | null | undefined,
  currency = 'USD',
  compact = false,
  hidden = false,
): string {
  if (hidden) return '••••••'
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  const code = currency.toUpperCase()
  const locale = CURRENCY_LOCALES[code] || 'en-US'
  const absVal = Math.abs(value)
  const maxFrac = code === 'JPY' ? 0 : compact ? 1 : absVal > 0 && absVal < 1 ? 6 : 2
  try {
    return new Intl.NumberFormat(locale, {
      style: 'currency',
      currency: code,
      notation: compact ? 'compact' : 'standard',
      maximumFractionDigits: maxFrac,
    }).format(value)
  } catch {
    return `${code} ${value.toFixed(2)}`
  }
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return '—'
  return `${value >= 0 ? '+' : ''}${value.toFixed(2)}%`
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return 'Unavailable'
  try {
    return new Date(iso).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return iso
  }
}
