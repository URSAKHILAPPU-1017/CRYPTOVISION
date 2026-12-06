import { createContext, useCallback, useContext, useEffect, useState, type ReactNode } from 'react'
import {
  fetchCurrentUser,
  fetchPortfolios,
  fetchSessionStatus,
  loginUser,
  logoutUser,
  registerUser,
  updateProfile,
  updateUserPreferences,
} from '../lib/api'
import type { PortfolioItem, UserProfile } from '../types'

interface AuthContextValue {
  user: UserProfile | null
  loading: boolean
  currency: string
  hideBalances: boolean
  numberFormat: 'standard' | 'compact'
  theme: 'dark' | 'light' | 'system'
  portfolios: PortfolioItem[]
  activePortfolioId: string | null
  setActivePortfolioId: (id: string | null) => void
  refreshUser: () => Promise<void>
  refreshPortfolios: () => Promise<PortfolioItem[]>
  signIn: (payload: { email: string; password: string; remember_me: boolean }) => Promise<UserProfile>
  signUp: (payload: Parameters<typeof registerUser>[0]) => Promise<UserProfile>
  signOut: () => Promise<void>
  setCurrency: (currency: string) => Promise<void>
  setTheme: (theme: 'dark' | 'light' | 'system') => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

function applyTheme(theme: 'dark' | 'light' | 'system') {
  const prefersLight = window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches
  const resolved = theme === 'system' ? (prefersLight ? 'light' : 'dark') : theme
  document.documentElement.setAttribute('data-theme', resolved)
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null)
  const [loading, setLoading] = useState(true)
  const [portfolios, setPortfolios] = useState<PortfolioItem[]>([])
  const [activePortfolioId, setActivePortfolioId] = useState<string | null>(null)

  const refreshPortfolios = useCallback(async () => {
    try {
      const list = await fetchPortfolios()
      setPortfolios(list)
      setActivePortfolioId((prev) => {
        if (prev && list.some((p) => p.id === prev)) return prev
        return list.find((p) => p.is_default)?.id ?? list[0]?.id ?? null
      })
      return list
    } catch {
      setPortfolios([])
      return []
    }
  }, [])

  const refreshUser = useCallback(async () => {
    try {
      const status = await fetchSessionStatus()
      if (!status.authenticated || !status.user) {
        setUser(null)
        setPortfolios([])
        setActivePortfolioId(null)
        return
      }
      setUser(status.user)
      applyTheme(status.user.preferences?.theme || 'dark')
      await refreshPortfolios()
    } catch {
      setUser(null)
      setPortfolios([])
      setActivePortfolioId(null)
    } finally {
      setLoading(false)
    }
  }, [refreshPortfolios])

  useEffect(() => {
    refreshUser()
  }, [refreshUser])

  const signIn = useCallback(
    async (payload: Parameters<typeof loginUser>[0]) => {
      const res = await loginUser(payload)
      setUser(res.user)
      applyTheme(res.user.preferences?.theme || 'dark')
      await refreshPortfolios()
      return res.user
    },
    [refreshPortfolios],
  )

  const signUp = useCallback(
    async (payload: Parameters<typeof registerUser>[0]) => {
      const res = await registerUser(payload)
      setUser(res.user)
      applyTheme(res.user.preferences?.theme || 'dark')
      await refreshPortfolios()
      return res.user
    },
    [refreshPortfolios],
  )

  const signOut = useCallback(async () => {
    try {
      await logoutUser()
    } finally {
      setUser(null)
      setPortfolios([])
      setActivePortfolioId(null)
    }
  }, [])

  const setCurrency = useCallback(
    async (currency: string) => {
      const updated = await updateProfile({ currency })
      setUser(updated)
    },
    [],
  )

  const setTheme = useCallback(async (theme: 'dark' | 'light' | 'system') => {
    applyTheme(theme)
    const prefs = await updateUserPreferences({ theme })
    setUser((prev) => (prev ? { ...prev, preferences: prefs } : prev))
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        currency: user?.currency || 'USD',
        hideBalances: Boolean(user?.preferences?.privacy_hide_balances),
        numberFormat: user?.preferences?.number_format || 'standard',
        theme: user?.preferences?.theme || 'dark',
        portfolios,
        activePortfolioId,
        setActivePortfolioId,
        refreshUser,
        refreshPortfolios,
        signIn,
        signUp,
        signOut,
        setCurrency,
        setTheme,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
