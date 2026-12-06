# CRYPTO VISION — Database Architecture (PostgreSQL & Neon Ready)

---

## 1. Architecture Overview

Crypto Vision uses a single centralized SQLAlchemy 2.x database layer backed by Alembic migrations (`backend/migrations/`):

```
React Frontend (VITE_API_BASE_URL)
        |
        v
FastAPI Backend (backend/app/main.py)
        |
        v
SQLAlchemy 2.x ORM (backend/app/core/database.py)
        |  make_url() / URL.create(), sslmode=require, NullPool or pooled
        v
PostgreSQL Database (Neon Cloud PostgreSQL in Stage 2)
```

- **No Supabase dependencies**: All Supabase client URLs, keys, Data API RLS scripts, and dual connection helpers have been removed.
- **No silent SQLite fallback**: When `DATABASE_URL` is missing, placeholder, or unreachable PostgreSQL, `/api/health/database` returns HTTP `503` (`connected: false`) and `scripts/check_db.py` exits with `[BLOCKED]` or `[FAIL]`. SQLite is blocked automatically when `ENVIRONMENT=production` or `VERCEL=1`.

---

## 2. Authoritative Configuration Variables (`backend/.env`)

- `DATABASE_URL` *(required)* — PostgreSQL connection URI (`postgresql://...` or `postgresql+psycopg://...`, automatically normalized to `postgresql+psycopg://`), or `sqlite:///./crypto_vision.db` for explicit local development only.
- `DB_SSL_MODE` *(default: `require`)* — Enforced TLS mode for non-local PostgreSQL hosts (`localhost` / `127.0.0.1` exempt).
- `DB_POOL_MODE` *(default: `auto`)*:
  - `auto`: Uses `NullPool` automatically when running inside serverless (`VERCEL=1` / `AWS_LAMBDA_FUNCTION_NAME`), or conservative `QueuePool` (`pool_size=5`, `max_overflow=5`, `pool_pre_ping=True`, `pool_recycle=300`, `pool_use_lifo=True`) on long-running servers.
  - `nullpool`: Forces `NullPool` for stateless serverless functions.
  - `pooled`: Forces SQLAlchemy connection pooling.
- `DB_CONNECT_TIMEOUT` *(default: `10`)* — PostgreSQL socket connection timeout in seconds.

---

## 3. Neon PostgreSQL Requirements (Stage 2)

1. Provision a **Neon PostgreSQL** project and database (`neondb`) in Stage 2.
2. Prefer Neon's **pooled** connection string (`-pooler` hostname) with `?sslmode=require` so short-lived API invocations and serverless endpoints do not exhaust database connection limits.
3. Special characters in passwords (`@`, `:`, `/`, `%`, `#`, `+`) are preserved safely via SQLAlchemy `URL` / `build_postgres_url()` and redacted cleanly from error diagnostics.
4. Neon scale-to-zero compute hibernation is handled cleanly via `pool_pre_ping=True`, `pool_recycle=300`, and `connect_timeout=10`.

---

## 4. Schema & Alembic Migrations

Preserved reversible revisions in `backend/migrations/versions/`:
- `0001_initial_auth` — `users`, `user_preferences`, `user_sessions`, `phone_verifications`, `audit_logs`
- `0002_full_platform_schema` — `portfolios`, `assets`, `transactions`, `watchlists`, `watchlist_items`, `market_snapshots`, `price_history`, `exchange_rates`, `alerts`, `notifications`, `model_versions`, `predictions`, `risk_snapshots`, `optimization_runs`, `news_articles`, `sentiment_results`, `investment_goals`, `reports`
- `0003_email_otp_and_nullable_phone` — `email_verifications` + nullable phone columns on `users`
- `0004_assistant_history` — `ai_assistant_history` (indexed by `user_id`, `portfolio_id`, and `(user_id, created_at)`)

### Migration & Verification Commands (Windows PowerShell)

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\check_db.py
```

### Live Health Check

- `GET /api/health/database` — executes `SELECT 1`, reports dialect, pool mode, host, SSL status, `public` table count, PostgreSQL version, and current `alembic_version`. Returns HTTP `200` when connected or `503` when disconnected/misconfigured.
