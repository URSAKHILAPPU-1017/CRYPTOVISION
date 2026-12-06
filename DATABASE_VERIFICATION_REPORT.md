# CRYPTO VISION — Database Verification Report

Date: 2026-12-06

---

## Live Neon PostgreSQL Verification Results

| Check | Status | Observed Evidence |
|---|---|---|
| `backend/.env` loaded & `DATABASE_URL` redacted | **[PASS]** | Neon pooled PostgreSQL host (`*.aws.neon.tech`), `db=neondb` (zero credentials printed) |
| Client-to-Neon TLS encryption | **[PASS]** | `libpq ssl_in_use = True` (`sslmode=require` active) |
| `SELECT 1` & PostgreSQL server version | **[PASS]** | `SELECT 1` returned `1`; `PostgreSQL 18.7 (3190d2f) on aarch64-unknown-linux-gnu, 64-bit` |
| Database name & role | **[PASS]** | `current_database() = neondb`, `current_user = neondb_owner` |
| Alembic migration (`0001` → `0004`) | **[PASS]** | `alembic upgrade head` exited `0`; `alembic_version = 0004_assistant_history` |
| Required tables verified (`scripts/check_db.py`) | **[PASS]** | `26` tables in `public` (`25` ORM models + `alembic_version`); `check_db_exit=0`, `DATABASE STATUS: CONNECTED` |
| Health endpoints against live Neon | **[PASS]** | `GET /api/health/database` (`200 OK`), `GET /api/health` (`200 OK`), `GET /api/health/version` (`200 OK`) |
| Auth & Profile persistence on Neon | **[PASS]** | Email OTP attempt, registration (`201`), `/users/me` (`200`), logout (`204`), login (`200`) verified via FastAPI `TestClient` against Neon (`_CaptureEmailTransport` mock used only for SMTP/Resend transport because `EMAIL_API_KEY` is still placeholder) |
| Portfolio, Transaction, Alert & Notification persistence on Neon | **[PASS]** | Portfolio CRUD (`201`/`200`), `BUY` transaction (`201`), FIFO summary (`$32,500.00`), Alert trigger (`1`), and Notification persistence verified in Neon |
| Two-user data isolation on Neon | **[PASS]** | User B received `404` on User A's portfolio/transaction/delete and `[]` on `/api/v1/alerts`; temporary QA rows deleted cleanly after test |
| Backend unit/API tests (`pytest -v`) | **[PASS]** | `compileall_exit=0`; `18 passed, 0 failures` (`25.95s`) |
| Frontend production build (`pnpm build`) | **[PASS]** | `tsc --noEmit && vite build` exited `0` (`2,442` modules) |
| Live Email OTP SMTP/Resend delivery (`check_email.py`) | **[BLOCKED]** | Missing real `EMAIL_FROM_ADDRESS` and `EMAIL_API_KEY` in `backend/.env` |
