# CRYPTO VISION — Backend Test & Live Neon Verification Report

Date: 2026-12-06

---

## 1. Automated Pytest Suite & Compilation

- **Syntax Compilation (`compileall -q app scripts tests`)**: Exit code `0`
- **Pytest Command (`backend\.venv\Scripts\python.exe -m pytest -v`)**: **18 passed, 0 failures** (`39.31s`, exit code `0`)
  - `PytestCollectionWarning` on helper `TestEmail` resolved by renaming to `StubEmailTransport` in [`backend/tests/test_platform.py`](backend/tests/test_platform.py).
  - Remaining 2 library deprecation warnings originate inside installed `fastapi.telemetry._api` and `fastapi.testclient` packages.
- **Test Modules Verified**:
  - `tests/test_accounting.py` (`4` tests): FIFO buy fee cost basis, partial sale realized P&L, negative-balance prevention, transfer in/out lot adjustments.
  - `tests/test_auth.py` (`7` tests): Unconfigured email `503` + disabled SMS channel, OTP registration enforcement, expiry/cooldown/attempt limit, login/refresh rotation/password reset, reserved username rejection, structured provider errors.
  - `tests/test_email_integration.py` (`5` tests): Email diagnostics, OTP email HTML/text safety, Resend retry/error mapping, SMTP STARTTLS/SSL handling, unverified login `403` guard.
  - `tests/test_platform.py` (`2` tests): Two-user portfolio isolation, FIFO summary & currency conversion, transaction edit, Risk Analysis, SLSQP Portfolio Optimizer, XGBoost predictions, Portfolio Doctor, AI Assistant history persistence/clear, alerts & notifications, ReportLab PDF export, `/api/health`, `/api/health/version`, `/api/health/database`, `CRON_SECRET` cron guard, and PostgreSQL `URL.create()` + `VERCEL=1` `NullPool` behavior.

---

## 2. Live Neon PostgreSQL Integration Verification

- **`backend/scripts/check_db.py`**: Exited `0` (`DATABASE STATUS: CONNECTED`, PostgreSQL `18.7`, database `neondb`, user `neondb_owner`, `libpq ssl_in_use = True`, `SELECT 1 -> 1`, `26` public tables / all `25` ORM tables verified, `alembic_version=0004_assistant_history`).
- **Live Feature Suite Against Neon (`verify_neon_full_stage2.py`)**:
  - `PASS S2-01`: `GET /api/health`, `GET /api/health/database`, `GET /api/health/version` returned `200 OK` (`postgres_connected: true`).
  - `PASS S2-02`: Email OTP verification record creation, user registration (`201`), `/api/v1/users/me` (`200`), logout (`204`), login (`200`) persisted in Neon. *(Email provider transport captured via `_CaptureEmailTransport` because `EMAIL_API_KEY` / `EMAIL_FROM_ADDRESS` remain unset locally.)*
  - `PASS S2-03`: Portfolio creation, retrieval, Buy transactions, and FIFO summary (`$90,000.00` USD) persisted in Neon.
  - `PASS S2-04`: Risk Analysis, SLSQP Optimizer, XGBoost Prediction, News Sentiment, and AI Assistant history persisted in Neon.
  - `PASS S2-05`: Alert creation, evaluation (`triggered_count: 1`), and notification persistence verified in Neon.
  - `PASS S2-06`: Two-user isolation verified against Neon (`User B` blocked `404` / `[]` across User A's portfolio, assistant history, and alerts). All temporary QA rows deleted cleanly after verification.
