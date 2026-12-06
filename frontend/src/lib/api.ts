import axios, { AxiosError, InternalAxiosRequestConfig } from 'axios'
import type {
  AlertRuleItem,
  CountryOption,
  MarketOverview,
  NotificationItem,
  PortfolioItem,
  PortfolioSummary,
  TransactionRecord,
  UserPreferences,
  UserProfile,
} from '../types'

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api/v1',
  withCredentials: true,
  timeout: 15000,
})

let memoryCsrfToken = ''

function readCookie(name: string): string {
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`))
  return match ? decodeURIComponent(match[1]) : ''
}

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const method = (config.method || 'get').toUpperCase()
  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = readCookie('cv_csrf_token') || memoryCsrfToken
    if (csrf) {
      config.headers.set('X-CSRF-Token', csrf)
    }
  }
  return config
})

let refreshPromise: Promise<boolean> | null = null

async function tryRefreshSession(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = api
      .post('/auth/refresh', {})
      .then((res) => {
        if (res.data?.csrf_token) memoryCsrfToken = res.data.csrf_token
        return true
      })
      .catch(() => false)
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const original = error.config as (InternalAxiosRequestConfig & { _retry?: boolean }) | undefined
    const url = original?.url || ''
    if (
      error.response?.status === 401 &&
      original &&
      !original._retry &&
      !url.includes('/auth/login') &&
      !url.includes('/auth/register') &&
      !url.includes('/auth/refresh')
    ) {
      original._retry = true
      const refreshed = await tryRefreshSession()
      if (refreshed) {
        return api(original)
      }
    }
    return Promise.reject(error)
  },
)

export function extractErrorMessage(err: unknown, fallback = 'Request failed.'): string {
  const ax = err as AxiosError<{ detail?: unknown }>
  if (ax?.code === 'ECONNABORTED') {
    return 'Request timed out while contacting the server. Please try again.'
  }
  if (!ax?.response) {
    return 'Cannot reach the Crypto Vision backend service. Ensure the FastAPI server is running.'
  }
  const detail = ax.response.data?.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string }
    if (first?.msg) return first.msg
  }
  if (ax.response.status === 503) {
    return 'Service is temporarily unavailable or email provider configuration is incomplete.'
  }
  if (ax.response.status === 502 || ax.response.status === 504) {
    return 'Backend gateway error. Verify the FastAPI backend and email provider are reachable.'
  }
  if (ax.response.status === 500) {
    return 'Backend server error. Ensure FastAPI is running and check server logs.'
  }
  if (ax.response.status === 429) {
    return 'Too many requests. Please wait and try again shortly.'
  }
  return fallback
}

// --- Auth & Countries ---
export async function fetchCountries(): Promise<CountryOption[]> {
  const { data } = await api.get<CountryOption[]>('/auth/countries')
  return data
}

export async function fetchEmailStatus(): Promise<{ configured: boolean; enabled: boolean; provider: string; missing_variables?: string[]; message: string }> {
  const { data } = await api.get('/auth/email-status')
  return data
}

export async function checkUsernameAvailability(username: string, fullName?: string) {
  const { data } = await api.get<{ username: string; available: boolean; reason?: string; suggestions: string[] }>(
    '/auth/username/check',
    { params: { username, full_name: fullName || undefined } },
  )
  return data
}

export async function sendEmailOtp(payload: {
  email: string
  full_name?: string
  username?: string
  purpose: 'register' | 'reset_password' | 'change_email'
  attempt_id?: string
}) {
  const { data } = await api.post<{
    attempt_id: string
    email_normalized: string
    expires_in_seconds: number
    resend_cooldown_seconds: number
    message: string
  }>('/auth/email/send-otp', payload)
  return data
}

export async function verifyEmailOtp(payload: {
  attempt_id: string
  email: string
  code: string
  purpose: 'register' | 'reset_password' | 'change_email'
}) {
  const { data } = await api.post<{
    verified: boolean
    attempt_id: string
    verification_proof: string
    expires_in_seconds: number
    message: string
  }>('/auth/email/verify-otp', payload)
  return data
}

export async function resetPasswordWithEmailOtp(payload: {
  email: string
  attempt_id: string
  verification_proof: string
  new_password: string
  confirm_password: string
}) {
  const { data } = await api.post<{ message: string }>('/auth/reset-password-email', payload)
  return data
}

export async function registerUser(payload: {
  full_name: string
  email: string
  country: string
  username: string
  password: string
  confirm_password: string
  agree_to_terms: boolean
  attempt_id: string
  verification_proof: string
}) {
  const { data } = await api.post<{ user: UserProfile; csrf_token: string; message: string }>('/auth/register', payload)
  memoryCsrfToken = data.csrf_token
  return data
}

export async function loginUser(payload: {
  email: string
  password: string
  remember_me: boolean
}) {
  const { data } = await api.post<{ user: UserProfile; csrf_token: string; message: string }>('/auth/login', payload)
  memoryCsrfToken = data.csrf_token
  return data
}

export async function logoutUser() {
  await api.post('/auth/logout', {})
  memoryCsrfToken = ''
}

export async function fetchCurrentUser(): Promise<UserProfile> {
  const { data } = await api.get<UserProfile>('/users/me')
  return data
}

export async function fetchSessionStatus(): Promise<{ authenticated: boolean; user: UserProfile | null }> {
  const { data } = await api.get<{ authenticated: boolean; user: UserProfile | null }>('/auth/session-status')
  return data
}

// --- Users & Settings ---
export async function updateProfile(payload: Partial<Pick<UserProfile, 'full_name' | 'username' | 'country' | 'currency' | 'avatar_url'>>) {
  const { data } = await api.patch<UserProfile>('/users/me', payload)
  return data
}

export async function updateUserPreferences(payload: Partial<UserPreferences>) {
  const { data } = await api.patch<UserPreferences>('/users/me/preferences', payload)
  return data
}

export async function changePassword(payload: {
  current_password: string
  new_password: string
  confirm_password: string
  revoke_other_sessions: boolean
}) {
  const { data } = await api.post<{ message: string }>('/auth/change-password', payload)
  return data
}

export async function fetchSessions() {
  const { data } = await api.get('/auth/sessions')
  return data as Array<{
    id: string
    user_agent: string | null
    ip_address: string | null
    created_at: string
    last_used_at: string | null
    expires_at: string
    is_current: boolean
  }>
}

export async function revokeOtherSessions() {
  const { data } = await api.post<{ revoked_count: number }>('/auth/sessions/logout-others', {})
  return data
}

export async function fetchAuditLogs() {
  const { data } = await api.get('/users/me/audit-logs')
  return data as Array<{ id: string; event: string; detail: string | null; ip_address: string | null; created_at: string }>
}

export async function exportAccountJson() {
  const { data } = await api.get('/users/me/export')
  return data
}

export async function deleteAccount(password: string) {
  const { data } = await api.post<{ message: string }>('/users/me/delete', { password, confirmation: 'DELETE' })
  return data
}

// --- Market & Currencies ---
export async function fetchMarketOverview(currency = 'USD', refresh = false): Promise<MarketOverview> {
  const { data } = await api.get<MarketOverview>('/market/overview', { params: { currency, refresh } })
  return data
}

export async function fetchMarketCoins(q?: string, currency = 'USD', refresh = false) {
  const { data } = await api.get('/market/coins', { params: { q: q || undefined, currency, refresh } })
  return data
}

export async function fetchCoinDetail(coinId: string, currency = 'USD', days = 90) {
  const { data } = await api.get(`/market/coins/${coinId}`, { params: { currency, days } })
  return data
}

export async function fetchSupportedCurrencies() {
  const { data } = await api.get('/market/currencies')
  return data
}

// --- Portfolios, Transactions, Watchlist ---
export async function fetchPortfolios(): Promise<PortfolioItem[]> {
  const { data } = await api.get<PortfolioItem[]>('/portfolios')
  return data
}

export async function createPortfolio(name: string, description?: string): Promise<PortfolioItem> {
  const { data } = await api.post<PortfolioItem>('/portfolios', { name, description })
  return data
}

export async function renamePortfolio(id: string, name: string, description?: string) {
  const { data } = await api.put(`/portfolios/${id}`, { name, description })
  return data
}

export async function deletePortfolio(id: string) {
  await api.delete(`/portfolios/${id}`)
}

export async function fetchPortfolioSummary(id: string, currency?: string): Promise<PortfolioSummary> {
  const { data } = await api.get<PortfolioSummary>(`/portfolios/${id}/summary`, { params: currency ? { currency } : undefined })
  return data
}

export async function fetchPortfolioPerformance(id: string, days = 30, currency?: string) {
  const { data } = await api.get(`/portfolios/${id}/performance`, { params: { days, currency } })
  return data
}

export async function fetchTransactions(portfolioId?: string): Promise<TransactionRecord[]> {
  const { data } = await api.get<TransactionRecord[]>('/transactions', { params: portfolioId ? { portfolio_id: portfolioId } : undefined })
  return data
}

export async function createTransaction(payload: {
  portfolio_id: string
  asset_id: string
  asset_symbol?: string
  asset_name?: string
  transaction_type: 'buy' | 'sell' | 'transfer_in' | 'transfer_out'
  quantity: string
  unit_price: string
  fee: string
  quote_currency: string
  occurred_at?: string
  exchange?: string
  notes?: string
}) {
  const { data } = await api.post('/transactions', payload)
  return data
}

export async function deleteTransaction(id: string) {
  await api.delete(`/transactions/${id}`)
}

export async function updateTransaction(
  id: string,
  payload: {
    transaction_type?: 'buy' | 'sell' | 'transfer_in' | 'transfer_out'
    quantity?: string
    unit_price?: string
    fee?: string
    occurred_at?: string
    exchange?: string
    notes?: string
  },
) {
  const { data } = await api.put(`/transactions/${id}`, payload)
  return data
}

export async function fetchWatchlist() {
  const { data } = await api.get('/watchlists')
  return data
}

export async function addToWatchlist(asset_id: string, symbol?: string, name?: string) {
  const { data } = await api.post('/watchlists/items', { asset_id, symbol, name })
  return data
}

export async function removeFromWatchlist(assetId: string) {
  await api.delete(`/watchlists/items/${assetId}`)
}

// --- Notifications & Alerts ---
export async function fetchNotifications(evaluate = false) {
  const { data } = await api.get<{ unread_count: number; items: NotificationItem[] }>('/notifications', { params: { evaluate } })
  return data
}

export async function markNotificationRead(id: string) {
  await api.post(`/notifications/${id}/read`, {})
}

export async function markAllNotificationsRead() {
  await api.post('/notifications/read-all', {})
}

export async function deleteNotification(id: string) {
  await api.delete(`/notifications/${id}`)
}

export async function fetchAlerts(): Promise<AlertRuleItem[]> {
  const { data } = await api.get<AlertRuleItem[]>('/alerts')
  return data
}

export async function createAlert(payload: {
  asset_id?: string
  symbol?: string
  alert_type: AlertRuleItem['alert_type']
  threshold_value: string
  currency: string
  cooldown_minutes?: number
}) {
  const { data } = await api.post('/alerts', payload)
  return data
}

export async function toggleAlert(id: string, is_enabled: boolean) {
  const { data } = await api.patch(`/alerts/${id}`, { is_enabled })
  return data
}

export async function deleteAlert(id: string) {
  await api.delete(`/alerts/${id}`)
}

// --- Intelligence (Risk, Optimizer, Predictions, News, Assistant, Doctor, Reports, Goals) ---
export async function runRiskAnalysis(portfolioId: string, window_days = 90, custom_shocks?: Record<string, number>) {
  const { data } = await api.post(`/intelligence/risk/${portfolioId}`, { window_days, custom_shocks })
  return data
}

export async function runOptimization(portfolioId: string, payload: { objective: 'max_sharpe' | 'min_volatility'; min_weight: number; max_weight: number; window_days: number }) {
  const { data } = await api.post(`/intelligence/optimize/${portfolioId}`, payload)
  return data
}

export async function fetchPrediction(assetId: string, horizon_days: 1 | 7 | 30, model: 'xgboost' | 'random_forest' | 'linear_regression') {
  const { data } = await api.get(`/intelligence/predict/${assetId}`, { params: { horizon_days, model } })
  return data
}

export async function fetchNewsSentiment(refresh = false) {
  const { data } = await api.get('/intelligence/news', { params: { refresh } })
  return data
}

export async function fetchPortfolioDoctor(portfolioId: string) {
  const { data } = await api.get(`/intelligence/doctor/${portfolioId}`)
  return data
}

export async function askAssistant(question: string, portfolio_id?: string | null) {
  const { data } = await api.post('/intelligence/assistant', { question, portfolio_id: portfolio_id || undefined })
  return data
}

export async function fetchAssistantHistory(limit = 30) {
  const { data } = await api.get('/intelligence/assistant/history', { params: { limit } })
  return data
}

export async function clearAssistantHistory() {
  await api.delete('/intelligence/assistant/history')
}

export async function fetchReports() {
  const { data } = await api.get('/intelligence/reports')
  return data
}

export async function downloadPdfReport(portfolioId: string): Promise<Blob> {
  const { data } = await api.post(`/intelligence/reports/${portfolioId}/pdf`, {}, { responseType: 'blob' })
  return data
}

export async function fetchGoals() {
  const { data } = await api.get('/intelligence/goals')
  return data
}

export async function createGoal(payload: {
  title: string
  portfolio_id?: string | null
  target_amount: string
  monthly_contribution: string
  target_date: string
  expected_annual_return_pct: number
}) {
  const { data } = await api.post('/intelligence/goals', payload)
  return data
}

export async function deleteGoal(id: string) {
  await api.delete(`/intelligence/goals/${id}`)
}

export { api }
