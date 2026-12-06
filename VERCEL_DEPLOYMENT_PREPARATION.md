# CRYPTO VISION — Vercel & Neon Deployment Preparation (Stage 1 Reference)

> **Stage 1 Scope:** Preparation and verification only. Do not deploy or push credentials during Stage 1.

---

## 1. Single-Project Vercel Repository & Build Layout

- **Root Entrypoint (`api/index.py`)**: Re-exports `backend/app/main.py:app` as Vercel's Python ASGI Serverless Function (`requirements.txt` at repository root excludes `pytest` for minimal bundle size).
- **Frontend (`frontend/`)**: Static Vite + React + TypeScript bundle (`pnpm build` → `frontend/dist/`).
- **Root [`vercel.json`](vercel.json)**: Builds `frontend/dist`, excludes dev/test/venv directories from `api/index.py`, routes `/api/*` → `/api/index.py` (same-origin requests via relative `/api/v1`), and falls back remaining routes to `/index.html`.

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
- **Cross-Origin Cookies (`COOKIE_SECURE` / `COOKIE_SAMESITE`)**: When `frontend` (`vercel.app`) and `backend` (`onrender.com` / custom API domain) are on different origins over HTTPS, set:
  - `ENVIRONMENT=production`
  - `COOKIE_SECURE=true`
  - `COOKIE_SAMESITE=none`
  - `CORS_ORIGINS=https://your-frontend.vercel.app`
  - `FRONTEND_URL=https://your-frontend.vercel.app`

---

## 4. Stage 2 Environment Variables Checklist

### Frontend (Vercel Project Settings → Environment Variables)
- `VITE_API_BASE_URL=https://your-backend-host/api/v1`

### Backend (Stage 2 Host Secret Manager)
- `ENVIRONMENT=production`
- `DATABASE_URL=postgresql://USER:PASSWORD@EP-HOST-pooler.REGION.aws.neon.tech/neondb?sslmode=require`
- `DB_SSL_MODE=require`
- `DB_POOL_MODE=auto` *(or `nullpool` for serverless)*
- `JWT_SECRET_KEY=<64-char-random-secret>`
- `FRONTEND_URL=https://your-frontend.vercel.app`
- `CORS_ORIGINS=https://your-frontend.vercel.app`
- `COOKIE_SECURE=true`
- `COOKIE_SAMESITE=none`
- `EMAIL_PROVIDER=resend` *(or `smtp`)*
- `EMAIL_API_KEY=<resend-key>`
- `EMAIL_FROM_ADDRESS=<verified-sender>`
- `EMAIL_FROM_NAME=CRYPTO VISION`

---

## 5. Stage 2 Execution Sequence (Do Not Start in Stage 1)

1. Provision Neon PostgreSQL database and copy the pooled `DATABASE_URL` privately.
2. Run `alembic upgrade head` and `python scripts/check_db.py` against Neon PostgreSQL.
3. Push the cleaned Stage 1 codebase to GitHub (`backend/.env` remains excluded by `.gitignore`).
4. Connect the GitHub repo to Vercel (`frontend/` root directory, set `VITE_API_BASE_URL`).
5. Deploy the backend container (`backend/Dockerfile`) and set all production environment secrets.
6. Verify `GET /api/health/database`, `GET /api/v1/health`, live Email OTP registration, login, and portfolio analytics.
