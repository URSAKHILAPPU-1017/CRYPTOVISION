# CRYPTO VISION

**"See the Market. Understand the Risk. Invest with Intelligence."**

Crypto Vision is a full-stack cryptocurrency portfolio management and financial intelligence platform powered by React, TypeScript, Vite, Python FastAPI, SQLAlchemy 2.x, Alembic, and PostgreSQL (**Neon PostgreSQL** target in Stage 2).

---

## Key Features

- **Authentication & Email OTP Verification**: Argon2id password hashing, 6-digit CSPRNG Email OTP (`Resend` or `SMTP` STARTTLS/SSL), HMAC-SHA256 OTP hashes, 5-minute expiration, 60-second resend cooldown, attempt caps, HttpOnly access & refresh cookies, `X-CSRF-Token` double-submit protection, session management, and two-user data isolation.
- **Market Data**: Real CoinGecko cryptocurrency prices, market cap, 24h volume, changes, rankings, trending/gainers/losers, historical price series, cache timestamps, and stale-data fallbacks.
- **Multi-Portfolio Management & FIFO Accounting**: Multi-portfolio CRUD, Buy/Sell/Transfer transactions, transaction edit/delete, CSV import/export, Decimal precision, partial sales, fee accounting, realized/unrealized P&L, and allocation analytics.
- **Multi-Currency Conversion**: Live ExchangeRate-API FX conversion across `USD`, `INR`, `GBP`, `EUR`, `JPY`, `AED`, `CAD`, `AUD`, and `SGD` without mutating stored transaction amounts.
- **AI/ML Price Predictions**: Chronological feature engineering (`SMA`, `EMA`, `RSI`, `MACD`, volatility, lag returns) with Linear Regression, Random Forest, and XGBoost walk-forward out-of-sample evaluation (`MAE`, `RMSE`, `MAPE`, directional accuracy) across 1D/7D/30D horizons.
- **Risk Analysis & Portfolio Optimization**: Volatility, Sharpe, Sortino, Maximum Drawdown, Beta, VaR/CVaR, HHI concentration, diversification ratio, correlation heatmap, stress tests, and SciPy SLSQP efficient frontier (`max_sharpe` / `min_volatility`).
- **News, Sentiment, AI Assistant, Alerts & Reports**: News aggregation + lexicon sentiment, Portfolio Doctor diagnostics, user-scoped AI Assistant persisted in `ai_assistant_history`, price/portfolio alerts, notifications, investment Goal Planner, and downloadable ReportLab PDF reports.

---

## Technology Stack

- **Frontend (`frontend/`)**: React 18, TypeScript, Vite, Tailwind CSS, React Router, Axios, Recharts, Framer Motion, Lucide React
- **Backend (`backend/`)**: Python 3.10+, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, `psycopg[binary]`, `argon2-cffi`, `python-jose`, `httpx`, Pandas, NumPy, SciPy, Scikit-learn, XGBoost, ReportLab
- **Database**: Standard PostgreSQL (`DATABASE_URL=`, Neon PostgreSQL in Stage 2; explicit `sqlite:///./crypto_vision.db` optional for local dev only)

---

## Project Structure

```
CRYPTOVISION - NEW/
├── vercel.json                # Multi-Service Vercel config (frontend Vite + backend FastAPI)
├── frontend/                  # React + TypeScript + Vite web client
│   ├── src/                   # Pages, components, contexts, typed API client
│   ├── vercel.json            # Standalone frontend SPA rewrite fallback
│   ├── package.json
│   └── .env.example
├── backend/                   # Python FastAPI + SQLAlchemy 2.x backend
│   ├── app/                   # API endpoints, domain FIFO engine, services, integrations, workers
│   ├── migrations/            # Alembic schema revisions (0001 -> 0004)
│   ├── scripts/               # Diagnostics (check_db.py, check_email.py)
│   ├── tests/                 # Automated pytest suite
│   ├── Dockerfile             # Production container image
│   ├── requirements.txt       # Production runtime dependencies (incl. xgboost-cpu)
│   ├── requirements-dev.txt   # Development & test dependencies (-r requirements.txt + pytest)
│   └── .env.example
├── docs/                      # Architecture & methodology notes
├── .gitignore                 # Excludes .env, *.db, node_modules, .venv, dist, caches
├── .env.example               # Root environment template (placeholders only)
├── DATABASE_ARCHITECTURE.md
├── VERCEL_DEPLOYMENT_PREPARATION.md
├── PROJECT_CLEANUP_AUDIT.md
├── PROJECT_VERIFICATION_REPORT.md
└── API_DOCUMENTATION.md
```

---

## Prerequisites

- **Node.js 18+** & **pnpm** (`corepack enable` or `npm install -g pnpm`)
- **Python 3.10+** (existing project virtual environment at `backend/.venv`)
- **PostgreSQL** (local PostgreSQL or Neon Cloud PostgreSQL in Stage 2) or explicit local SQLite for offline development

---

## Local Setup & Running (Windows PowerShell)

### 1. Configure Environment Variables

Copy templates and fill secrets **locally only** (never commit `.env` or paste credentials into chat):

```powershell
Copy-Item backend\.env.example backend\.env
```

Required settings in `backend/.env`:
- `DATABASE_URL=` — PostgreSQL URI (`postgresql://USER:PASSWORD@HOST/neondb?sslmode=require`), or explicit `sqlite:///./crypto_vision.db` for local dev
- `JWT_SECRET_KEY=` — random 32+ character signing secret
- Email provider credentials (`EMAIL_PROVIDER`, `EMAIL_API_KEY` or `SMTP_*`, `EMAIL_FROM_ADDRESS`, `EMAIL_FROM_NAME`) for live Email OTP delivery

Optional frontend overrides in `frontend/.env`:
```powershell
Copy-Item frontend\.env.example frontend\.env
```
*(Leave `VITE_API_BASE_URL` unset during local Vite dev to proxy `/api` cleanly to `http://127.0.0.1:8000`.)*

### 2. Backend Setup, Migrations & Server

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe scripts\check_db.py
.\.venv\Scripts\python.exe scripts\check_email.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
*(Use `-r requirements.txt` for production/runtime-only installs, and `-r requirements-dev.txt` when running `pytest` locally or in CI.)*

### 3. Frontend Setup & Dev Server

```powershell
cd frontend
pnpm install
pnpm dev
```

Visit `http://localhost:3000`.

---

## Testing & Production Build

```powershell
# Backend syntax & pytest suite (requires backend/requirements-dev.txt)
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m compileall -q app scripts tests
.\.venv\Scripts\python.exe -m pytest -v

# Frontend TypeScript check & production build
cd frontend
pnpm install --frozen-lockfile
pnpm build
```

---

## Stage 2 Deployment (GitHub + Neon PostgreSQL + Vercel)

- **GitHub Repository**: `https://github.com/URSAKHILAPPU-1017/CRYPTOVISION.git`
- **Single-Project Vercel Multi-Service Layout**: Root [`vercel.json`](vercel.json) defines `services.frontend` (`frontend/`, Vite) and `services.backend` (`backend/`, FastAPI entrypoint `app.main:app`, runtime dependencies in [`backend/requirements.txt`](backend/requirements.txt)), routing `/api/(.*)` to `backend` and `/(.*)` to `frontend` on one public domain with `VITE_API_BASE_URL` unset.
- See [`DATABASE_ARCHITECTURE.md`](DATABASE_ARCHITECTURE.md) for Neon PostgreSQL `DATABASE_URL`, TLS (`sslmode=require`), and serverless `NullPool` configuration.
- See [`VERCEL_DEPLOYMENT_PREPARATION.md`](VERCEL_DEPLOYMENT_PREPARATION.md) for Vercel environment variables, Python runtime sizing, and `CRON_SECRET`-authenticated alert scheduling (`/api/v1/cron/evaluate-alerts`).
- See [`API_DOCUMENTATION.md`](API_DOCUMENTATION.md) for complete REST API documentation.

---

## Security Considerations

- `.env` and `*.db` files are excluded via `.gitignore`; `.env.example` contains placeholders only.
- User identity is derived strictly from verified HttpOnly JWT cookies/bearer sessions (`X-CSRF-Token` required on state-changing requests); frontend user IDs are never trusted.
- Error handlers and [`scripts/check_db.py`](backend/scripts/check_db.py) redact database credentials cleanly and never silently fall back to SQLite in production or when PostgreSQL is misconfigured.
