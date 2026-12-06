# Crypto Vision Engineering Assessment (Reconciled)

## Summary of Resolved Issues

The initial Manus-generated codebase had critical gaps: registration occurred on `/register` instead of `/signup` without phone OTP verification and dead-ended into `403 Verification is pending`; tokens were stored in `localStorage`/`sessionStorage`; dashboard/portfolio/market pages rendered hardcoded `previewData`; and Manus leftovers (`manus-routes.json`, `.humanoid-*` CSS) remained in the repository.

All application layers have since been repaired, integrated, and tested locally:
- **Authentication & OTP**: `/signup` -> Email OTP (`Resend` / `SMTP`, 6-digit CSPRNG, 5-min expiry, HMAC-SHA256 hash) -> single-use proof -> atomic registration -> `HttpOnly` cookie session -> automatic `/app` dashboard entry; `/login` uses Email + Password (active SMS OTP disabled cleanly while `sms.py` is preserved).
- **Database & Supabase**: Complete SQLAlchemy 2.0 schema + Alembic migration `0002_full_platform_schema`, `postgresql+psycopg` SSL pooling, `/api/v1/health` reporting dialect/connectivity/Alembic revision, and `backend/scripts/verify_supabase.py`.
- **Market, FX, Portfolio & Intelligence**: Live CoinGecko, Open ER API FX, CoinDesk RSS/CryptoPanic news, FIFO multi-portfolio ledger with CSV/Edit/Delete, Risk Engine, SLSQP Optimizer, chronological XGBoost/RF/Ridge forecasts, Alerts + background worker, ReportLab PDF, and full Settings.

## Remaining External Dependencies

1. **Supabase PostgreSQL Connection**: Code and migrations (`0003_email_otp_and_nullable_phone`) are ready for `https://dcjkqdknquofdtfhxcst.supabase.co`; live cloud verification requires setting `DATABASE_URL` (with your Supabase PostgreSQL password) in `.env`.
2. **Email OTP Delivery**: Live email delivery requires `EMAIL_PROVIDER` (`resend` or `smtp`) and `EMAIL_API_KEY` (or `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`) in `.env`.
3. **Optional Providers**: `COINGECKO_API_KEY`, `EXCHANGE_RATE_API_KEY`, `CRYPTOPANIC_API_KEY`, `LLM_API_KEY`, and `REDIS_URL`.
