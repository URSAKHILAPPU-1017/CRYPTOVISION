# CRYPTO VISION — Required Vercel Environment Variables (Stage 2 Reference)

Configure all private secrets **exclusively inside the Vercel Dashboard** (Project → Settings → Environment Variables across Preview and Production). **Never commit real secret values to Git.**

---

## Backend Service Variables (`services.backend` — `backend/`, `app.main:app`)

| Variable | Scope | Example / Production Guidance | Required |
|---|---|---|---|
| `ENVIRONMENT` | Preview, Production | `production` | Yes |
| `DATABASE_URL` | Preview, Production | Neon pooled PostgreSQL URI (`postgresql://USER:PASSWORD@EP-HOST-pooler.REGION.aws.neon.tech/neondb?sslmode=require`) | Yes |
| `DIRECT_URL` | Optional / Local Migrations | Unpooled Neon URI if running migrations separately | Optional |
| `DB_SSL_MODE` | Preview, Production | `require` | Yes |
| `DB_POOL_MODE` | Preview, Production | `auto` *(automatically activates SQLAlchemy `NullPool` when `VERCEL=1`)* | Yes |
| `JWT_SECRET_KEY` | Preview, Production | Newly generated cryptographically random 64-character secret (do not reuse dev secret) | Yes |
| `ACCESS_TOKEN_MINUTES` | Preview, Production | `15` | Yes |
| `REFRESH_TOKEN_DAYS` | Preview, Production | `30` | Yes |
| `COOKIE_SECURE` | Preview, Production | `true` *(HTTPS required in Vercel)* | Yes |
| `COOKIE_SAMESITE` | Preview, Production | `lax` *(same-origin via root `vercel.json` `/api/*` rewrite)* | Yes |
| `FRONTEND_URL` | Preview, Production | Your actual deployed `https://<project>.vercel.app` URL | Yes |
| `CORS_ORIGINS` | Preview, Production | `https://<project>.vercel.app` | Yes |
| `EMAIL_PROVIDER` | Preview, Production | `resend` *(or `smtp`)* | Yes for live OTP |
| `EMAIL_API_KEY` | Preview, Production | Private Resend API key (`re_...`) | Yes for live OTP |
| `EMAIL_FROM_ADDRESS` | Preview, Production | Verified sender domain address (e.g. `no-reply@yourdomain.com`) | Yes for live OTP |
| `EMAIL_FROM_NAME` | Preview, Production | `CRYPTO VISION` | Yes |
| `CRON_SECRET` | Preview, Production | Random 32+ char Bearer secret protecting `/api/v1/cron/evaluate-alerts` | Recommended |
| `ENABLE_BACKGROUND_ALERT_WORKER` | Preview, Production | `false` *(must remain `false` on serverless Vercel)* | Yes |
| `COINGECKO_API_KEY` | Preview, Production | Optional CoinGecko Demo/Pro key for higher rate limits | Optional |
| `EXCHANGE_RATE_API_KEY` | Preview, Production | Optional ExchangeRate-API key | Optional |
| `CRYPTOPANIC_API_KEY` | Preview, Production | Optional CryptoPanic news feed key | Optional |
| `LLM_PROVIDER` | Preview, Production | `gemini` | Optional |
| `LLM_MODEL` | Preview, Production | `gemini-2.0-flash` | Optional |
| `LLM_API_KEY` | Preview, Production | Optional Gemini API key for conversational assistant synthesis | Optional |

---

## Frontend Public Variables (Vercel Build Time)

| Variable | Scope | Guidance |
|---|---|---|
| `VITE_API_BASE_URL` | Optional | Leave **unset** (or set `/api/v1`) for single-project same-origin Vercel deployment. **Never place DB URLs, JWT secrets, or email keys in any `VITE_` variable.** |
