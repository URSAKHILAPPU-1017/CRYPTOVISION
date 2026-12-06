# CRYPTO VISION — Neon PostgreSQL Schema Report

Date: 2026-12-06  
Target Database: `neondb` (PostgreSQL `18.7`, schema `public`, Alembic revision `0004_assistant_history`)

---

## Verified Tables in `public` Schema (`26` Tables Total)

Observed directly via `sqlalchemy.inspect(engine)` against live Neon PostgreSQL:

| Table Name | Columns | Foreign Keys | Indexes | Unique Constraints | Domain |
|---|---:|---:|---:|---:|---|
| `users` | 26 | 0 | 9 | 5 | Accounts, Argon2id hashes, email/username normalization, lockouts |
| `user_preferences` | 11 | 1 | 0 | 0 | Theme, formatting, notification toggles, default portfolio |
| `user_sessions` | 9 | 1 | 2 | 1 | Refresh token hashes, expiry, revocation, rotation tracking |
| `email_verifications` | 15 | 1 | 3 | 1 | Active Email OTP hashes, attempts, cooldowns, single-use proofs |
| `phone_verifications` | 16 | 1 | 3 | 1 | Disabled legacy SMS verification records |
| `audit_logs` | 6 | 1 | 1 | 0 | Security & authentication audit trail |
| `portfolios` | 7 | 1 | 2 | 1 | Multi-portfolio headers (`uq_portfolio_user_name`) |
| `assets` | 7 | 0 | 2 | 1 | Cryptocurrency catalog & rankings |
| `transactions` | 19 | 2 | 2 | 0 | Decimal-safe `buy`/`sell`/`transfer` ledger & original FX audit |
| `watchlists` | 4 | 1 | 1 | 0 | User watchlists |
| `watchlist_items` | 6 | 1 | 1 | 1 | Tracked assets per watchlist |
| `market_snapshots` | 16 | 0 | 2 | 0 | CoinGecko cached prices, market cap, volume, sparklines |
| `price_history` | 7 | 0 | 2 | 1 | Historical market price points |
| `exchange_rates` | 5 | 0 | 0 | 0 | FX rates (`USD` base across supported fiats) |
| `alerts` | 11 | 1 | 1 | 0 | Price, 24h %, and portfolio alert rules + cooldowns |
| `notifications` | 9 | 1 | 1 | 0 | User notification feed & read/unread timestamps |
| `model_versions` | 14 | 0 | 1 | 0 | ML model metadata & training windows |
| `predictions` | 11 | 1 | 1 | 0 | Cached forecast outputs & evaluation metrics |
| `risk_snapshots` | 7 | 2 | 0 | 0 | Computed volatility, Sharpe, Sortino, VaR/CVaR, drawdown |
| `optimization_runs` | 6 | 2 | 0 | 0 | SLSQP efficient frontier & target weight allocations |
| `news_articles` | 10 | 0 | 3 | 2 | Deduplicated crypto news feed |
| `sentiment_results` | 6 | 1 | 1 | 1 | Lexicon/NLP sentiment labels & scores |
| `investment_goals` | 10 | 2 | 1 | 0 | Financial goals & monthly contribution projections |
| `reports` | 8 | 2 | 1 | 0 | Generated portfolio report metadata |
| `ai_assistant_history` | 9 | 2 | 4 | 0 | Persisted user-scoped AI Assistant conversation turns |
| `alembic_version` | 1 | 0 | 0 | 0 | Alembic schema version tracker (`0004_assistant_history`) |
