# CRYPTO VISION — Database Deployment Report (Stage 2)

Last updated: 2026-12-06

---

## Current Status: **[PASS]** — Connected & Migrated on Live Neon PostgreSQL

Crypto Vision is verified live against **Neon Cloud PostgreSQL 18.7** (`neondb`, role `neondb_owner`) using TLS (`libpq ssl_in_use = True`).

---

## Verified Neon PostgreSQL Execution Details

- **Connection**: Neon pooled TLS endpoint (`<neon-pooled-host>.aws.neon.tech`), database `neondb`, role `neondb_owner`, TLS active (`libpq ssl_in_use = True`), `SELECT 1` returned `1`.
- **Alembic Migrations**: `alembic upgrade head` applied `0001_initial_auth` → `0002_full_platform_schema` → `0003_email_otp_phone` → `0004_assistant_history` cleanly (`26` tables verified in `public`).
- **Endpoint & CRUD Checks**: `GET /api/health/database`, `/api/health`, `/api/health/version`, OTP registration persistence, login/logout, portfolio creation, transaction FIFO valuation, alert evaluation, notification persistence, and two-user data isolation all passed against live Neon, and temporary QA rows were cleaned up afterward.
- **Security**: `backend/.env` remains gitignored (`git status --short` clean of `.env`), `.env.example` contains placeholders only, and `DATABASE_URL` is never exposed to React or API responses.
