# CRYPTO VISION — Vercel Deployment Report (Stage 2)

Last updated: 2026-12-06

---

## Current Status: **[BLOCKED]** (Awaiting `vercel login` / Vercel Dashboard GitHub Integration)

`npx --yes vercel whoami` returned `Logged out. Run vercel login to log in.` No preview or production Vercel deployment was created yet; no production URL is claimed.

---

## Verified Single-Project Deployment Readiness

- **GitHub Source**: `https://github.com/URSAKHILAPPU-1017/CRYPTOVISION.git` (branch `main`, commit `a962e3b6cefaf6a50926cdfed1b9c670046be4d4`).
- **Unified Entrypoints & Routing**:
  - `vercel.json`: Builds `frontend/dist` (`cd frontend && pnpm install --frozen-lockfile`, `cd frontend && pnpm build`), excludes `frontend/**`, `backend/tests/**`, `backend/.venv/**`, `backend/venv/**`, `docs/**`, `*.md`, `*.db` from `api/index.py`, routes `/api/:path*` → `/api/index.py`, and rewrites remaining routes to `/index.html`.
  - `api/index.py`: Exports `backend/app/main.py:app` cleanly (`ASGI root OK: Crypto Vision API`).
  - `requirements.txt` (root): Runtime production dependencies without `pytest`.
- **Serverless Readiness**:
  - `GET /api/health`, `GET /api/health/database`, and `GET /api/health/version` verified in `pytest` (`18 passed`).
  - `ENABLE_BACKGROUND_ALERT_WORKER=false` (never spawns permanent background threads on Vercel); `GET`/`POST /api/v1/cron/evaluate-alerts` protected by `CRON_SECRET` Bearer authentication.
  - Note on Python Bundle Size: Runtime ML/SciPy stack measures `~392 MB` uncompressed locally, inside Vercel's `500 MB` standard Python limit (with `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` available up to `5 GB` if needed).

---

## Remaining Actions to Deploy Preview & Production

1. Authenticate Vercel CLI locally (`npx vercel login`) **or** import `URSAKHILAPPU-1017/CRYPTOVISION` at <https://vercel.com/new> with Root Directory `.`.
2. Add Production & Preview environment variables privately in the Vercel Dashboard:
   - `ENVIRONMENT=production`
   - `DATABASE_URL=<neon-pooled-url>`
   - `DB_SSL_MODE=require`
   - `DB_POOL_MODE=auto`
   - `JWT_SECRET_KEY=<new-64-char-random-secret>`
   - `CRON_SECRET=<new-32-char-random-secret>`
   - `ACCESS_TOKEN_MINUTES=15`
   - `REFRESH_TOKEN_DAYS=30`
   - `COOKIE_SECURE=true`
   - `COOKIE_SAMESITE=lax`
   - `FRONTEND_URL=https://<your-vercel-domain>.vercel.app`
   - `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`
   - `EMAIL_PROVIDER=resend`
   - `EMAIL_API_KEY=<real-resend-key>`
   - `EMAIL_FROM_ADDRESS=<verified-sender>`
   - `EMAIL_FROM_NAME=CRYPTO VISION`
3. Deploy Preview first, test live `/api/health/database`, `/api/health`, and full UI/API flows, then promote to Production.
