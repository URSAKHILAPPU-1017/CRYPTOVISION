# CRYPTO VISION — Vercel & Neon Multi-Service Deployment Reference

> **Architecture:** Single Vercel project with two services (`frontend` + `backend`) behind one public domain, backed by Neon PostgreSQL.

---

## 1. Vercel Multi-Service Repository & Build Layout

- **Frontend Service (`services.frontend`, root `frontend/`)**: Static Vite + React + TypeScript bundle built with `pnpm@12.23.0` (`pnpm build` → `dist/`) and internal SPA rewrite `/(.*) → /index.html`.
- **Backend Service (`services.backend`, root `backend/`)**: FastAPI ASGI application (`entrypoint: "app.main:app"` resolving `backend/app/main.py:app`) using [`backend/requirements.txt`](backend/requirements.txt) (`xgboost-cpu>=2.1.0`, `uvicorn>=0.34.0`; `pytest` separated into [`backend/requirements-dev.txt`](backend/requirements-dev.txt)).
- **Root [`vercel.json`](vercel.json)**: Excludes dev/test/venv/cache files from `app/main.py`, preserves original paths for `/api/(.*) → { "service": "backend" }`, routes `/(.*) → { "service": "frontend" }`, and relies on Vercel's default Fluid Compute execution duration (`300s` default on Hobby & Pro) rather than artificially capping `maxDuration` at `30s`, protecting ML forecasting (`xgboost-cpu` + CoinGecko retries), SciPy SLSQP portfolio optimization, and ReportLab PDF generation.

---

## 2. Measured Python Bundle Footprint vs. Vercel Limits

During inspection of `backend/.venv/Lib/site-packages`, the measured uncompressed package sizes are:

| Package | Uncompressed Size | Usage |
|---|---:|---|
| `xgboost` | 138.3 MB | Gradient-boosted price forecasting |
| `scipy` | 111.1 MB | SLSQP Portfolio Optimizer & efficient frontier |
| `pandas` | 52.5 MB | Market/historical timeseries & indicators |
| `scikit-learn` (`sklearn`) | 36.6 MB | Random Forest, Ridge regression, ML evaluation metrics |
| `numpy` | 28.5 MB | Numerical matrix / VaR / return math |
| `sqlalchemy` + `fastapi` + `psycopg` + `reportlab` + `argon2` | ~24.9 MB | Core REST API, ORM, PostgreSQL driver, PDF reports, Auth |

**Vercel Python Function Limit Finding:** Per official Vercel Python runtime docs, the standard Python Serverless Function limit is **500 MB uncompressed** (and up to **5 GB** with `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` on Fluid compute). Crypto Vision's production runtime dependencies total `~392 MB` uncompressed (under the 500 MB standard limit), and `NullPool` is enabled automatically when `VERCEL=1`. If cold-start optimization or larger models are desired later, `backend/Dockerfile` also remains ready for container deployment.

---

## 3. Serverless & Background Worker Limitations

- **Background Alert Worker (`app/workers/alert_worker.py`)**: Persistent infinite loops cannot run inside Vercel serverless invocations.
  - Keep `ENABLE_BACKGROUND_ALERT_WORKER=false` in serverless environments.
  - Alert evaluation already runs request-driven via `GET /api/v1/notifications?evaluate=true` and `POST /api/v1/alerts/evaluate` (which can also be invoked by an external cron scheduler or Render/Container worker in Stage 2).
- **Rate Limiter (`app/core/rate_limit.py`)**: Sliding-window rate limiting runs cleanly in-process without requiring Redis; for multi-instance production horizontal scaling behind a load balancer, upgrade edge rate limits at Cloudflare/Vercel WAF.
- **Same-Origin Cookies (`COOKIE_SECURE` / `COOKIE_SAMESITE`)**: Under the Vercel Multi-Service single-domain layout (`/api/(.*)` → `backend`, `/(.*)` → `frontend`), requests share the same origin, so set:
  - `ENVIRONMENT=production`
  - `COOKIE_SECURE=true`
  - `COOKIE_SAMESITE=lax`
  - `CORS_ORIGINS=https://your-project.vercel.app`
  - `FRONTEND_URL=https://your-project.vercel.app`

---

## 4. Stage 2 Environment Variables Checklist

### Frontend (Vercel Project Settings → Environment Variables)
- Leave `VITE_API_BASE_URL` **unset** so [`frontend/src/lib/api.ts`](frontend/src/lib/api.ts) defaults to relative `/api/v1` on the same domain.

### Backend (Vercel Project Settings → Environment Variables)
- `ENVIRONMENT=production`
- `DATABASE_URL=postgresql://USER:PASSWORD@EP-HOST-pooler.REGION.aws.neon.tech/neondb?sslmode=require`
- `DB_SSL_MODE=require`
- `DB_POOL_MODE=auto`
- `JWT_SECRET_KEY=<64-char-random-secret>`
- `FRONTEND_URL=https://your-project.vercel.app`
- `CORS_ORIGINS=https://your-project.vercel.app`
- `COOKIE_SECURE=true`
- `COOKIE_SAMESITE=lax`
- `EMAIL_PROVIDER=resend` *(or `smtp`)*
- `EMAIL_API_KEY=<resend-key>`
- `EMAIL_FROM_ADDRESS=<verified-sender>`
- `EMAIL_FROM_NAME=CRYPTO VISION`

---

## 5. Deployment Sequence

1. Provision Neon PostgreSQL database and copy the pooled `DATABASE_URL` privately.
2. Run `alembic upgrade head` and `python scripts/check_db.py` against Neon PostgreSQL.
3. Push the repository to GitHub (`backend/.env` remains excluded by `.gitignore`).
4. Import the repository root (`.`) in Vercel so root [`vercel.json`](vercel.json) provisions both `frontend` and `backend` services automatically, leaving `VITE_API_BASE_URL` unset.
5. Configure all backend environment variables in Vercel Project Settings and deploy.
6. Verify `GET /api/health/database`, `GET /api/v1/health`, live Email OTP registration, login, React deep links (`/app/insights`), and portfolio analytics.
