import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Activity,
  ArrowLeftRight,
  Bell,
  Bot,
  ChevronDown,
  CircleHelp,
  Command,
  Compass,
  FileText,
  Gauge,
  Hexagon,
  LogOut,
  Menu,
  Moon,
  Newspaper,
  Search,
  Settings,
  ShieldAlert,
  SlidersHorizontal,
  Sparkles,
  Star,
  Sun,
  UserRound,
  WalletCards,
  X,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { useAuth } from '../context/AuthContext'
import {
  deleteNotification,
  fetchMarketCoins,
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../lib/api'
import { formatDateTime, formatMoney } from '../lib/format'
import type { MarketCoin, NotificationItem } from '../types'

const CURRENCIES = ['USD', 'INR', 'GBP', 'EUR', 'JPY', 'AED', 'CAD', 'AUD', 'SGD', 'CHF']

const navItems = [
  { to: '/app', label: 'Overview', icon: Gauge },
  { to: '/app/portfolio', label: 'My Portfolio', icon: WalletCards },
  { to: '/app/transactions', label: 'Transactions', icon: ArrowLeftRight },
  { to: '/app/explore', label: 'Explore Markets', icon: Compass },
  { to: '/app/watchlist', label: 'Watchlist', icon: Star },
  { to: '/app/insights', label: 'AI Insights', icon: Sparkles },
  { to: '/app/risk', label: 'Risk Analysis', icon: ShieldAlert },
  { to: '/app/optimizer', label: 'Portfolio Optimizer', icon: SlidersHorizontal },
  { to: '/app/news', label: 'News & Sentiment', icon: Newspaper },
  { to: '/app/reports', label: 'Reports', icon: FileText },
  { to: '/app/alerts', label: 'Alerts', icon: Activity },
  { to: '/app/assistant', label: 'AI Assistant', icon: Bot },
  { to: '/app/settings', label: 'Settings', icon: Settings },
]

export function AppShell() {
  const { user, currency, setCurrency, theme, setTheme, portfolios, activePortfolioId, setActivePortfolioId, signOut } = useAuth()
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [profileOpen, setProfileOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [helpOpen, setHelpOpen] = useState(false)

  const [notifications, setNotifications] = useState<NotificationItem[]>([])
  const [unreadCount, setUnreadCount] = useState(0)
  const [searchQuery, setSearchQuery] = useState('')
  const [searchResults, setSearchResults] = useState<MarketCoin[]>([])

  const location = useLocation()
  const navigate = useNavigate()
  const current =
    navItems.find((item) => location.pathname === item.to || (item.to !== '/app' && location.pathname.startsWith(item.to)))?.label ??
    'Overview'

  const loadNotifications = (evaluate = false) => {
    fetchNotifications(evaluate)
      .then((res) => {
        setNotifications(res.items)
        setUnreadCount(res.unread_count)
      })
      .catch(() => {})
  }

  useEffect(() => {
    loadNotifications(true)
    const timer = window.setInterval(() => loadNotifications(true), 60000)
    return () => window.clearInterval(timer)
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setSearchOpen((v) => !v)
      }
      if (e.key === 'Escape') {
        setSearchOpen(false)
        setProfileOpen(false)
        setNotifOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    if (!searchOpen) return
    const t = window.setTimeout(() => {
      fetchMarketCoins(searchQuery, currency)
        .then((res) => setSearchResults((res.coins || []).slice(0, 8)))
        .catch(() => {})
    }, 200)
    return () => window.clearTimeout(t)
  }, [searchOpen, searchQuery, currency])

  const initials = (user?.full_name || user?.username || 'CV')
    .split(/\s+/)
    .map((p) => p[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

  async function handleSignOut() {
    setProfileOpen(false)
    await signOut()
    navigate('/login', { replace: true })
  }

  return (
    <div className="app-layout">
      <aside className={`sidebar ${sidebarOpen ? 'is-open' : ''}`}>
        <div className="brand lockup">
          <span className="brand-mark"><Hexagon size={16} /></span>
          <span><b>CRYPTO</b><b>VISION</b></span>
        </div>
        <button className="sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="Close navigation"><X size={18} /></button>

        <div className="workspace-switcher">
          <span className="workspace-avatar">{initials}</span>
          <div className="workspace-select-wrap">
            <small>PORTFOLIO</small>
            {portfolios.length > 0 ? (
              <select
                aria-label="Active portfolio"
                value={activePortfolioId || ''}
                onChange={(e) => setActivePortfolioId(e.target.value)}
              >
                {portfolios.map((p) => (
                  <option key={p.id} value={p.id}>{p.name}</option>
                ))}
              </select>
            ) : (
              <b>No portfolio yet</b>
            )}
          </div>
        </div>

        <nav className="sidebar-nav">
          <div className="nav-group">
            <span className="eyebrow">PLATFORM</span>
            {navItems.map(({ to, label, icon: Icon }) => (
              <NavLink
                end={to === '/app'}
                to={to}
                key={to}
                onClick={() => setSidebarOpen(false)}
                className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
              >
                <Icon size={16} />
                <span>{label}</span>
              </NavLink>
            ))}
          </div>
        </nav>

        <div className="sidebar-bottom">
          <button type="button" className="nav-link ghost" onClick={() => setHelpOpen(true)}>
            <CircleHelp size={16} /><span>Help & Support</span>
          </button>
          <button type="button" className="nav-link ghost" onClick={handleSignOut}>
            <LogOut size={16} /><span>Sign out</span>
          </button>
        </div>
      </aside>

      <main className="app-main">
        <header className="app-topbar">
          <div className="topbar-left">
            <button className="mobile-menu" onClick={() => setSidebarOpen(true)} aria-label="Open navigation"><Menu size={19} /></button>
            <div className="breadcrumb">
              <span>@{user?.username}</span>
              <span>/</span>
              <b>{current}</b>
            </div>
          </div>

          <div className="topbar-actions">
            <button type="button" className="search-button" onClick={() => setSearchOpen(true)}>
              <Search size={15} />
              <span>Search markets</span>
              <kbd><Command size={11} /> K</kbd>
            </button>

            <select
              aria-label="Display currency"
              className="currency-select"
              value={currency}
              onChange={(e) => setCurrency(e.target.value)}
            >
              {CURRENCIES.map((code) => (
                <option key={code} value={code}>{code}</option>
              ))}
            </select>

            <button
              type="button"
              className="icon-button"
              aria-label="Toggle theme"
              title={`Theme: ${theme}`}
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            >
              {theme === 'light' ? <Sun size={17} /> : <Moon size={17} />}
            </button>

            <div className="profile-wrap">
              <button
                type="button"
                className="icon-button notification"
                aria-label="Notifications"
                onClick={() => {
                  setNotifOpen((v) => !v)
                  setProfileOpen(false)
                  loadNotifications(false)
                }}
              >
                <Bell size={17} />
                {unreadCount > 0 && <span className="notif-badge">{unreadCount > 9 ? '9+' : unreadCount}</span>}
              </button>

              {notifOpen && (
                <div className="dropdown-panel notif-panel">
                  <div className="dropdown-head">
                    <b>Notifications ({unreadCount} unread)</b>
                    {unreadCount > 0 && (
                      <button
                        type="button"
                        className="text-link inline-btn"
                        onClick={async () => {
                          await markAllNotificationsRead()
                          loadNotifications(false)
                        }}
                      >
                        Mark all read
                      </button>
                    )}
                  </div>
                  <div className="notif-list">
                    {notifications.length === 0 && <div className="dropdown-empty">No notifications yet.</div>}
                    {notifications.slice(0, 8).map((item) => (
                      <div key={item.id} className={`notif-item ${item.is_read ? '' : 'unread'}`}>
                        <div
                          className="notif-body"
                          onClick={async () => {
                            if (!item.is_read) {
                              await markNotificationRead(item.id)
                              loadNotifications(false)
                            }
                          }}
                        >
                          <span className="eyebrow">{item.category.toUpperCase()}</span>
                          <b>{item.title}</b>
                          <p>{item.message}</p>
                          <small>{formatDateTime(item.created_at)}</small>
                        </div>
                        <button
                          type="button"
                          className="icon-button"
                          aria-label="Delete notification"
                          onClick={async () => {
                            await deleteNotification(item.id)
                            loadNotifications(false)
                          }}
                        >
                          <X size={13} />
                        </button>
                      </div>
                    ))}
                  </div>
                  <Link to="/app/alerts" className="dropdown-foot" onClick={() => setNotifOpen(false)}>
                    Manage price & portfolio alerts →
                  </Link>
                </div>
              )}
            </div>

            <div className="profile-wrap">
              <button
                type="button"
                className="profile-chip"
                onClick={() => {
                  setProfileOpen((v) => !v)
                  setNotifOpen(false)
                }}
                aria-expanded={profileOpen}
              >
                <span className="avatar">{initials}</span>
                <span className="profile-name-hide">{user?.full_name}</span>
                <ChevronDown size={14} />
              </button>

              {profileOpen && (
                <div className="profile-menu">
                  <div className="profile-menu-header">
                    <b>{user?.full_name}</b>
                    <small>@{user?.username} · {user?.currency}</small>
                  </div>
                  <Link to="/app/settings?tab=profile" onClick={() => setProfileOpen(false)}><UserRound size={14} /> Profile</Link>
                  <Link to="/app/settings?tab=account" onClick={() => setProfileOpen(false)}><Settings size={14} /> Account Settings</Link>
                  <Link to="/app/settings?tab=security" onClick={() => setProfileOpen(false)}><ShieldAlert size={14} /> Security & Sessions</Link>
                  <Link to="/app/settings?tab=currency" onClick={() => setProfileOpen(false)}><SlidersHorizontal size={14} /> Currency & Appearance</Link>
                  <Link to="/app/alerts" onClick={() => setProfileOpen(false)}><Bell size={14} /> Notifications & Alerts</Link>
                  <button type="button" onClick={() => { setProfileOpen(false); setHelpOpen(true) }}><CircleHelp size={14} /> Help & Support</button>
                  <button type="button" className="danger-btn" onClick={handleSignOut}><LogOut size={14} /> Logout</button>
                </div>
              )}
            </div>
          </div>
        </header>

        <div className="app-content">
          <Outlet />
        </div>
      </main>

      {searchOpen && (
        <div className="modal-backdrop" onClick={() => setSearchOpen(false)}>
          <div className="modal-card search-modal" onClick={(e) => e.stopPropagation()}>
            <div className="search-modal-input">
              <Search size={16} />
              <input
                autoFocus
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search Bitcoin, Ethereum, Solana…"
              />
              <button type="button" className="icon-button" onClick={() => setSearchOpen(false)}><X size={16} /></button>
            </div>
            <div className="search-results">
              {searchResults.map((coin) => (
                <button
                  key={coin.asset_id}
                  type="button"
                  className="search-result-row"
                  onClick={() => {
                    setSearchOpen(false)
                    navigate(`/app/explore/${coin.asset_id}`)
                  }}
                >
                  <span><b>{coin.name}</b> <small>{coin.symbol}</small></span>
                  <span className="mono">{formatMoney(coin.price, currency)}</span>
                </button>
              ))}
              {searchResults.length === 0 && <div className="dropdown-empty">No matching coins found.</div>}
            </div>
          </div>
        </div>
      )}

      {helpOpen && (
        <div className="modal-backdrop" onClick={() => setHelpOpen(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h3>Crypto Vision Help & Methodology</h3>
              <button type="button" className="icon-button" onClick={() => setHelpOpen(false)}><X size={16} /></button>
            </div>
            <div className="legal-copy">
              <p><b>Portfolio Accounting:</b> All holdings, cost basis, and realized/unrealized P&L are calculated in the Python backend using FIFO lots from your recorded transactions.</p>
              <p><b>Market & FX Data:</b> Prices refresh from CoinGecko and exchange rates from Open ER API with explicit freshness timestamps and stale-data warnings.</p>
              <p><b>Support:</b> Review your login history, active sessions, or export your JSON/CSV records anytime in Settings.</p>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
