import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { ErrorBoundary } from './components/ErrorBoundary'
import { ProtectedRoute } from './components/ProtectedRoute'
import { AppShell } from './components/AppShell'
import { LandingPage } from './pages/LandingPage'
import { LoginPage } from './pages/LoginPage'
import { SignUpPage } from './pages/SignUpPage'
import { DashboardPage } from './pages/DashboardPage'
import { PortfolioPage } from './pages/PortfolioPage'
import { TransactionsPage } from './pages/TransactionsPage'
import { ExplorePage } from './pages/ExplorePage'
import { WatchlistPage } from './pages/WatchlistPage'
import { InsightsPage } from './pages/InsightsPage'
import { RiskPage } from './pages/RiskPage'
import { OptimizerPage } from './pages/OptimizerPage'
import { NewsPage } from './pages/NewsPage'
import { ReportsPage } from './pages/ReportsPage'
import { AlertsPage } from './pages/AlertsPage'
import { AssistantPage } from './pages/AssistantPage'
import { SettingsPage } from './pages/SettingsPage'
import './styles.css'

export default function App() {
  return (
    <ErrorBoundary>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignUpPage />} />
            <Route path="/register" element={<Navigate to="/signup" replace />} />
            <Route element={<ProtectedRoute />}>
              <Route path="/app" element={<AppShell />}>
                <Route index element={<DashboardPage />} />
                <Route path="portfolio" element={<PortfolioPage />} />
                <Route path="transactions" element={<TransactionsPage />} />
                <Route path="explore" element={<ExplorePage />} />
                <Route path="explore/:coinId" element={<ExplorePage />} />
                <Route path="watchlist" element={<WatchlistPage />} />
                <Route path="insights" element={<InsightsPage />} />
                <Route path="risk" element={<RiskPage />} />
                <Route path="optimizer" element={<OptimizerPage />} />
                <Route path="news" element={<NewsPage />} />
                <Route path="reports" element={<ReportsPage />} />
                <Route path="alerts" element={<AlertsPage />} />
                <Route path="assistant" element={<AssistantPage />} />
                <Route path="settings" element={<SettingsPage />} />
              </Route>
            </Route>
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </ErrorBoundary>
  )
}
