# CRYPTO VISION — API Documentation

Base API prefix: `/api/v1` (except root probe `/` and database probe `/api/health/database`).
Authentication uses `HttpOnly` access + refresh cookies paired with the `X-CSRF-Token` double-submit header on mutating requests.

---

## System & Health

- `GET /` — Service liveness probe (`{"service": "Crypto Vision API", "status": "online"}`).
- `GET /api/health` (and `/api/v1/health`) — Overall service health distinguishing app status, DB status, Email OTP config, and market/FX cache freshness.
- `GET /api/health/database` (and `/api/v1/health/database`) — Real PostgreSQL / database connectivity probe (`200` when `SELECT 1` passes; `503` when misconfigured or unreachable; reports dialect, pool_mode, host, SSL status, table count, `alembic_revision`).
- `GET /api/health/version` (and `/api/v1/health/version`) — Runtime metadata (`service`, `version`, `environment`, `python_version`, `serverless`, `pool_mode`, `alembic_revision`).

---

## Authentication (`/api/v1/auth`)

- `GET /api/v1/auth/countries` — Supported country & default currency list.
- `GET /api/v1/auth/email-status` — Safe diagnostic showing whether Email OTP provider is configured (`configured`, `provider`, `missing_variables`).
- `GET /api/v1/auth/sms-status` — Reports SMS OTP status (`enabled: false`).
- `GET /api/v1/auth/username/check?username=...` — Format, reserved-word, and uniqueness check.
- `POST /api/v1/auth/email/send-otp` — Sends 6-digit CSPRNG Email OTP (`purpose`: `register` | `reset_password` | `change_email`; 60s cooldown, 5-min TTL, HMAC-SHA256 stored hash). Returns `503` if email provider is unconfigured.
- `POST /api/v1/auth/email/verify-otp` — Validates OTP (max 5 attempts) and issues single-use `verification_proof`.
- `POST /api/v1/auth/register` — Verifies registration `attempt_id` + `verification_proof`, hashes password with Argon2id, creates user + preferences, issues HttpOnly session cookies + CSRF token.
- `POST /api/v1/auth/login` — Authenticates email + password (blocks unverified users with `403`).
- `POST /api/v1/auth/refresh` — Rotates refresh token and detects token reuse.
- `POST /api/v1/auth/logout` — Revokes active session and clears auth cookies.
- `POST /api/v1/auth/reset-password-email` — Resets password with verified email OTP proof and revokes prior sessions.
- `POST /api/v1/auth/change-password` — Updates authenticated user password cleanly.
- `GET /api/v1/auth/sessions` — Lists active & recent user sessions.
- `DELETE /api/v1/auth/sessions/{session_id}` — Revokes a specific session.
- `POST /api/v1/auth/sessions/logout-others` — Revokes all sessions except current.
- `GET /api/v1/auth/session-status` — Checks whether caller holds a valid session.
- `GET /api/v1/auth/me` — Returns current authenticated user profile.

---

## Users & Settings (`/api/v1/users`)

- `GET /api/v1/users/me` — Fetch profile + preferences.
- `PATCH /api/v1/users/me` — Update full name, username, country, currency, or avatar URL.
- `PATCH /api/v1/users/me/preferences` — Update currency, risk profile, notification preferences.
- `POST /api/v1/users/me/email` — Update account email after verifying new address via Email OTP proof.
- `GET /api/v1/users/me/audit-logs` — List security audit trail for current user.
- `GET /api/v1/users/me/export` — Export user profile, portfolios, and transactions as JSON.
- `POST /api/v1/users/me/delete` — Permanently delete user account and cascade-owned records.

---

## Market Data (`/api/v1/market`)

- `GET /api/v1/market/currencies` — Supported fiat display currencies & active FX rates (`USD`, `INR`, `EUR`, `GBP`, etc.).
- `GET /api/v1/market/overview` — Global market summary, gainers, losers, and cache freshness metadata.
- `GET /api/v1/market/coins` — Paginated cryptocurrency snapshots (`page`, `per_page`, `search`, `currency`).
- `GET /api/v1/market/coins/{coin_id}` — Detailed coin snapshot.
- `GET /api/v1/market/history/{coin_id}` — Historical price series (`days`, `currency`).

---

## Portfolios, Transactions & Watchlists (`/api/v1`)

- `GET /api/v1/portfolios` — List user's portfolios.
- `POST /api/v1/portfolios` — Create a portfolio.
- `PUT /api/v1/portfolios/{portfolio_id}` — Rename/update portfolio.
- `DELETE /api/v1/portfolios/{portfolio_id}` — Delete portfolio.
- `GET /api/v1/portfolios/{portfolio_id}/summary` — FIFO holdings, cost basis, market value, unrealized & realized P&L in requested currency.
- `GET /api/v1/portfolios/{portfolio_id}/performance` — Historical portfolio value curve vs invested capital.
- `GET /api/v1/transactions` — List transactions (filterable by `portfolio_id`).
- `POST /api/v1/transactions` — Record `buy`, `sell`, `transfer_in`, or `transfer_out` (validates sufficient FIFO balance on sell/out).
- `PUT /api/v1/transactions/{transaction_id}` — Update transaction (revalidating FIFO integrity across sequence).
- `DELETE /api/v1/transactions/{transaction_id}` — Delete transaction cleanly.
- `GET /api/v1/portfolios/{portfolio_id}/export-csv` — Download portfolio transactions CSV.
- `POST /api/v1/portfolios/{portfolio_id}/import-csv` — Bulk import transactions from CSV.
- `GET /api/v1/watchlists` — Fetch user watchlist items with live prices.
- `POST /api/v1/watchlists/items` — Add coin to watchlist.
- `DELETE /api/v1/watchlists/items/{asset_id}` — Remove coin from watchlist.

---

## Alerts & Notifications (`/api/v1`)

- `GET /api/v1/notifications` — List user notifications & unread count.
- `POST /api/v1/notifications/{notification_id}/read` — Mark single notification read.
- `POST /api/v1/notifications/read-all` — Mark all notifications read.
- `DELETE /api/v1/notifications/{notification_id}` — Delete notification.
- `GET /api/v1/alerts` — List user alert rules.
- `POST /api/v1/alerts` — Create alert rule (`price_above`, `price_below`, `portfolio_value_above`, `portfolio_value_below`).
- `PATCH /api/v1/alerts/{alert_id}` — Enable/disable/update alert rule.
- `DELETE /api/v1/alerts/{alert_id}` — Delete alert rule.
- `POST /api/v1/alerts/evaluate` — Evaluate active alerts immediately and generate notifications.
- `GET/POST /api/v1/cron/evaluate-alerts` — Bearer-authenticated (`CRON_SECRET`) scheduled alert evaluator across active users (suitable for Vercel Cron / external schedulers).

---

## Financial Intelligence, AI, Reports & Goals (`/api/v1/intelligence`)

- `POST /api/v1/intelligence/risk/{portfolio_id}` — Compute Volatility, Sharpe, Sortino, Max Drawdown, Beta vs BTC, Historical VaR/CVaR (95%), HHI concentration, diversification ratio, correlation matrix, and stress tests.
- `POST /api/v1/intelligence/optimize/{portfolio_id}` — Mean-variance SLSQP optimization (`max_sharpe` / `min_volatility`) + efficient frontier points.
- `GET /api/v1/intelligence/predict/{asset_id}` — Chronological out-of-sample walk-forward evaluation (`xgboost`, `random_forest`, `linear_regression`) + 1D/7D/30D forecast + disclaimer.
- `GET /api/v1/intelligence/news` — Fetch & score crypto news sentiment.
- `GET /api/v1/intelligence/doctor/{portfolio_id}` — Automated concentration, volatility, Sharpe, and correlation health diagnosis.
- `POST /api/v1/intelligence/assistant` — User-scoped tool-grounded AI financial assistant (persists turn to `ai_assistant_history`).
- `GET /api/v1/intelligence/assistant/history` — Retrieve authenticated user's persisted AI assistant history.
- `DELETE /api/v1/intelligence/assistant/history` — Clear authenticated user's AI assistant history.
- `GET /api/v1/intelligence/reports` — List saved report summaries.
- `POST /api/v1/intelligence/reports/{portfolio_id}/pdf` — Generate & stream downloadable ReportLab PDF portfolio report.
- `GET /api/v1/intelligence/goals` — List goals with compound monthly projections.
- `POST /api/v1/intelligence/goals` — Create investment goal.
- `DELETE /api/v1/intelligence/goals/{goal_id}` — Delete goal.
