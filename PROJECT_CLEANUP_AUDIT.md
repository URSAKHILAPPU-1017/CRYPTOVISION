# CRYPTO VISION — STAGE 1 PROJECT CLEANUP & ARCHITECTURE AUDIT

Date: 2026-12-06

---

## 1. Existing Architecture & Inventory

### Frontend (`frontend/`)
- **Stack**: React 18, TypeScript (`~5.7.2`), Vite (`^6.0.7`), Tailwind CSS (`^3.4.17`), React Router (`^7.1.1`), Axios (`^1.7.9`), Recharts (`^2.15.0`), Framer Motion (`^11.15.0`), Lucide React (`^0.468.0`).
- **Entry & Routing**: `frontend/src/main.tsx` → `frontend/src/App.tsx` (20+ UI views across 17 page modules including Landing, SignUp with Email OTP, Login, Overview, Market Explorer, Asset Detail, Portfolio Management, Transactions, Watchlists, Risk Analysis, Portfolio Optimizer, AI Insights/ML Predictions, News & Sentiment, AI Assistant, Price Alerts, Notifications, Settings/Profile, and Reports + Goal Planner).
- **Verified Cleanliness**: Zero Supabase SDK dependencies (`@supabase/*` absent) and zero `supabase` references anywhere in `frontend/src/`.

### Backend (`backend/`)
- **Entry Point**: `backend/app/main.py` exposing FastAPI `app` (`uvicorn app.main:app --port 8000`).
- **Modules**:
  - `app/api/v1/endpoints/`: `auth.py`, `users.py`, `market.py`, `portfolios.py`, `notifications.py`, `intelligence.py`, `system.py`
  - `app/services/`: `portfolio_service.py`, `risk_service.py`, `optimizer_service.py`, `ml_service.py`, `news_service.py`, `assistant_service.py`, `alert_service.py`, `report_service.py`
  - `app/integrations/`: `email.py` (`Resend` / `SMTP`), `market.py` (`CoinGecko`), `fx.py` (`ExchangeRate-API`), `sms.py` (disabled cleanly via `SMS_VERIFICATION_ENABLED=false`)
  - `app/domain/accounting.py` (FIFO cost-basis accounting)
  - `app/core/`: `config.py`, `database.py`, `security.py`, `rate_limit.py`, `countries.py`, `logging_config.py`
  - `app/workers/alert_worker.py` (optional loop disabled by default for stateless/serverless readiness)
  - `migrations/`: `0001_initial_auth` → `0005_supabase_rls_hardening`

---

## 2. Issues & Cleanup Targets Identified

### A. Supabase-Specific Coupling & Obsolete Scripts/Docs
- `backend/app/core/config.py`: `supabase_url`, `supabase_publishable_key`, `is_supabase_postgres`, plus split `DB_HOST`/`DB_PORT`/`DB_NAME`/`DB_USER`/`DB_PASSWORD` conflicting alongside `DATABASE_URL`.
- `backend/app/core/database.py`: `supabase_postgres_configured` output field in health check; pool defaults not configured with serverless `NullPool` mode (`VERCEL=1` / `DB_POOL_MODE=nullpool`).
- `backend/scripts/verify_supabase.py`: Supabase-specific verification helper referencing removed/optional fields.
- `backend/scripts/check_db.py`: Tailored to Supabase Session Pooler messaging.
- `backend/migrations/versions/0005_supabase_rls_hardening.py`: Supabase PostgREST Data API (`anon`/`authenticated` roles) RLS migration not needed under direct Neon PostgreSQL + FastAPI backend access.
- `.agents/skills/supabase/` & `.agents/skills/supabase-postgres-best-practices/` & `skills-lock.json`: Installed Supabase agent skill packs.
- Previous documentation (`DATABASE_SETUP.md`, `DEPLOYMENT_GUIDE.md`, `PROJECT_COMPLETION_REPORT.md`, `plan.md`, `TODO.md`, `.env.example`, `backend/.env.example`) referencing Supabase.

### B. Unused / Heavy Dependencies & Duplicate Environments
- `phonenumbers>=8.13.50` (**79.5 MB** in `site-packages`): Only used for simple E.164 normalization on disabled SMS helpers; replaceable with a 10-line regex normalizer.
- `redis>=5.2.0` (**4.4 MB** in `site-packages`): Optional unused dependency in `rate_limit.py` (application uses thread-safe in-memory sliding-window limiting; Phase 7 prohibits introducing Redis unnecessarily).
- **Important Measured Footprint Note for Vercel Python Functions**: Remaining scientific/ML stack (`xgboost` 138.3 MB + `scipy` 111.1 MB + `pandas` 52.5 MB + `sklearn` 36.6 MB + `numpy` 28.5 MB = ~367 MB) exceeds Vercel's 250 MB uncompressed serverless Python bundle cap, meaning either `backend/Dockerfile` container hosting or offloading heavy ML to a dedicated worker is required in Stage 2.
- Duplicate Python virtualenv `backend/venv/` alongside active `backend/.venv/` (gitignored).
- Duplicate archive `CryptoVision-source.zip` at repository root.

### C. Minor Frontend Dead CSS
- `frontend/src/styles.css` contains leftover `.humanoid-stage` / `.humanoid-caption` CSS selectors from the previously removed 3D humanoid hero.

---

## 3. Cleanup Action Plan

| Action | Target | Purpose |
|---|---|---|
| **Downgrade & Delete** | `0005_supabase_rls_hardening.py` | Cleanly revert `alembic_version` on local DB to `0004_assistant_history` and remove Supabase Data API RLS migration |
| **Delete** | `backend/scripts/verify_supabase.py`, `.agents/`, `skills-lock.json`, `CryptoVision-source.zip`, `plan.md`, `TODO.md`, `DATABASE_SETUP.md`, `DEPLOYMENT_GUIDE.md`, `PROJECT_COMPLETION_REPORT.md` | Eliminate Supabase tooling, duplicate archives, and superseded docs |
| **Modify** | `backend/app/core/config.py`, `database.py`, `migrations/env.py`, `scripts/check_db.py`, `system.py` | Single authoritative `DATABASE_URL=` with `URL` parsing, SSL, Neon `pool_pre_ping`/`NullPool` serverless support, and clear failure states |
| **Modify** | `backend/app/core/rate_limit.py`, `backend/app/core/security.py`, `backend/requirements.txt` | Remove `redis` & `phonenumbers` dependencies without breaking tests or API contracts |
| **Modify** | `frontend/src/styles.css` | Remove dead `.humanoid-*` CSS |
| **Modify / Create** | `.env.example`, `backend/.env.example`, `README.md`, `DATABASE_ARCHITECTURE.md`, `VERCEL_DEPLOYMENT_PREPARATION.md`, `PROJECT_VERIFICATION_REPORT.md`, `API_DOCUMENTATION.md` | Document clean Neon PostgreSQL + Vercel Stage 2 readiness accurately |

---

## 4. Target Stage 1 Architecture

```
React + TypeScript + Vite (frontend/)
        |  HTTP/HTTPS JSON + HttpOnly Cookies + X-CSRF-Token (VITE_API_BASE_URL)
        v
Python FastAPI Modular Monolith (backend/app/main.py)
        |  SQLAlchemy 2.x (make_url / URL.create, sslmode=require, NullPool or pooled)
        v
PostgreSQL / Neon Cloud PostgreSQL (DATABASE_URL, Alembic 0001 -> 0004)
```
