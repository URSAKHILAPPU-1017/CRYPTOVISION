export interface CountryOption {
  code: string
  name: string
  dial_code: string
  currency: string
  currency_symbol: string
}

export interface UserPreferences {
  theme: 'dark' | 'light' | 'system'
  number_format: 'standard' | 'compact'
  privacy_hide_balances: boolean
  email_alerts: boolean
  price_alerts: boolean
  market_alerts: boolean
  security_alerts: boolean
  news_alerts: boolean
  default_portfolio_id: string | null
}

export interface UserProfile {
  id: string
  full_name: string
  email: string
  phone: string
  country: string
  country_code?: string | null
  currency: string
  username: string
  avatar_url?: string | null
  email_verified: boolean
  phone_verified: boolean
  created_at: string
  preferences?: UserPreferences | null
}

export interface PortfolioItem {
  id: string
  name: string
  description?: string | null
  is_default: boolean
  created_at: string
}

export interface HoldingItem {
  asset_id: string
  symbol: string
  name: string
  image_url?: string | null
  quantity: number
  avg_buy_price: number
  current_price: number | null
  current_price_usd: number | null
  change_24h_pct: number
  cost_basis: number
  cost_basis_usd: number
  market_value: number | null
  market_value_usd: number | null
  unrealized_pnl: number | null
  unrealized_pnl_pct: number | null
  realized_pnl: number
  allocation_pct: number
}

export interface TransactionRecord {
  id: string
  portfolio_id?: string
  asset_id: string
  symbol: string
  name: string
  transaction_type: 'buy' | 'sell' | 'transfer_in' | 'transfer_out'
  quantity: number
  unit_price?: number
  unit_price_usd?: number
  fee?: number
  fee_usd?: number
  original_unit_price?: number
  original_fee?: number
  quote_currency?: string
  occurred_at: string
  exchange?: string | null
  notes?: string | null
}

export interface PortfolioSummary {
  portfolio_id: string
  portfolio_name: string
  is_empty: boolean
  currency: string
  fx_rate: number
  fx_status: string
  fx_source: string
  fx_updated_at: string | null
  market_status: 'live' | 'cached' | 'stale' | 'unavailable'
  market_source: string
  market_updated_at: string | null
  market_warning: string | null
  total_value: number
  invested: number
  unrealized_pnl: number
  unrealized_pnl_pct: number
  realized_pnl: number
  today_pnl: number
  today_pnl_pct: number
  holdings: HoldingItem[]
  recent_transactions: TransactionRecord[]
}

export interface MarketCoin {
  asset_id: string
  symbol: string
  name: string
  image_url?: string | null
  price: number
  price_usd: number
  change_24h_pct: number
  high_24h: number | null
  low_24h: number | null
  market_cap: number | null
  volume_24h: number | null
  circulating_supply: number | null
  total_supply: number | null
  market_cap_rank: number | null
  sparkline: number[]
  source: string
  fetched_at: string
}

export interface MarketOverview {
  currency: string
  fx_rate: number
  fx_status: string
  status: 'live' | 'cached' | 'stale' | 'unavailable'
  source: string
  updated_at: string | null
  warning: string | null
  total_market_cap: number
  total_volume_24h: number
  btc: MarketCoin | null
  eth: MarketCoin | null
  trending: MarketCoin[]
  gainers: MarketCoin[]
  losers: MarketCoin[]
  coins: MarketCoin[]
}

export interface NotificationItem {
  id: string
  category: string
  title: string
  message: string
  is_read: boolean
  read_at: string | null
  created_at: string
}

export interface AlertRuleItem {
  id: string
  asset_id: string | null
  symbol: string | null
  alert_type: 'price_above' | 'price_below' | 'pct_change_24h' | 'portfolio_value_above' | 'portfolio_value_below'
  threshold_value: number
  currency: string
  is_enabled: boolean
  cooldown_minutes: number
  last_triggered_at: string | null
  created_at: string
}
