# CRYPTO VISION — Vercel Multi-Service Migration Report

Date: 2026-12-07

---

## 1. Summary

CRYPTO VISION has been migrated from the legacy single-root Vercel configuration (`api/index.py` + root `requirements.txt`) to **Vercel's Multi-Service (`services`) architecture** inside a single Vercel project, a single deployment, and a single public domain:

- **`frontend` service**: `root: "frontend/"`, `framework: "vite"`, `installCommand: "npx --yes pnpm@12.23.0 install --frozen-lockfile"`, `buildCommand: "npx --yes pnpm@12.23.0 build"`, `outputDirectory: "dist"`, internal SPA fallback `/(.*) → /index.html`.
- **`backend` service**: `root: "backend/"`, `framework: "fastapi"`, `entrypoint: "app.main:app"`, runtime dependencies in `backend/requirements.txt` (`xgboost-cpu>=2.1.0`, `uvicorn>=0.34.0`), `functions["app/main.py"].excludeFiles` omitting tests, scripts, virtualenvs, markdown docs, `.db` files, and caches.
- **Public Routing**: Top-level `rewrites` forward `/api/(.*)` → `{ "service": "backend" }` (preserving `/api/v1/*` and `/api/health*` paths verbatim) and `/(.*)` → `{ "service": "frontend" }`.
- **Service Bindings**: Not required — `frontend` is a browser-side Vite SPA calling relative `/api/v1` (`VITE_API_BASE_URL` unset) over the same public origin.

---

## 2. Safeguards & Architecture Decisions

1. **Duplicate Root Entrypoints Removed**: Deleted `api/index.py` (which only re-exported `backend/app/main.py:app`) and root `requirements.txt` so Vercel detects only `frontend` and `backend`. Confirmed zero remaining code/config/CI imports or references.
2. **`backend/requirements.txt` vs `backend/requirements-dev.txt`**: Moved `pytest>=8.3.4` out of `backend/requirements.txt` into `backend/requirements-dev.txt` (`-r requirements.txt`) and kept `uvicorn>=0.34.0` + `xgboost-cpu>=2.1.0` and all production dependencies intact. Updated `README.md`, `VERCEL_DEPLOYMENT_PREPARATION.md`, and `VERCEL_ENVIRONMENT_VARIABLES.md`.
3. **Function Duration (`maxDuration`) Evaluation**: Evaluated ML forecasting (`xgboost-cpu` + 365D CoinGecko history retries), SciPy SLSQP portfolio optimization, ReportLab PDF generation, AI Assistant synthesis, and Neon cold-start handshakes against Vercel Fluid Compute limits (**300s default** on both Hobby and Pro; 300s max Hobby / 800s max Pro). Omitted an artificial `maxDuration: 30` cap in `vercel.json` so endpoints receive Vercel's full platform default budget instead of timing out prematurely at 30s.

---

## 3. Verification Results

- **JSON Schema & Vercel CLI (`68.6.0`)**:
  - Validated `vercel.json` against `https://openapi.vercel.sh/vercel.json`: zero unknown top-level, service-level, or function-level keys.
  - `npx --yes vercel dev --local --yes` recognized both services cleanly (`• frontend [Vite]`, `• backend [FastAPI]`); local startup halted on `[backend]` only because local `backend/.venv` is Python `3.10.11` whereas `vercel-runtime==0.26.0` requires `Python >=3.12` (Vercel Cloud provisions `Python 3.12+` automatically).
- **FastAPI Entrypoint & OpenAPI Check**:
  - `app.main:app` resolved `backend/app/main.py` (`FastAPI`), `startup_heavy_modules: []`, `66` OpenAPI paths including `/api/health`, `/api/health/database`, `/api/health/version`, and `/api/v1/*`.
- **Backend Compile & Test Suite**:
  - `compileall -q app scripts tests` exited `0`; `pytest -v` passed **18 passed, 0 failures** (`39.33s`).
- **Live Neon PostgreSQL Verification**:
  - `scripts/check_db.py`: `DATABASE STATUS: CONNECTED` (PostgreSQL `18.7`, TLS `libpq ssl_in_use = True`, `26` tables, `alembic_version=0004_assistant_history`).
  - Live Stage 2 integration suite (`verify_neon_full_stage2.py`): `PASS S2-01` through `PASS S2-06` + `CLEANUP`.
- **Frontend Frozen Install, Build & Same-Origin Routing**:
  - `pnpm install --frozen-lockfile` (`428ms`) and `pnpm build` (`24.00s`, `2,442` modules) exited `0`.
  - Built JS assets verified with `VITE_API_BASE_URL` unset (`/api/v1` present, zero `localhost:8000` leak).
  - Live FastAPI + Vite verification passed (`200`) across `/api/health`, `/api/health/database`, `/api/health/version`, `/api/v1/health`, `/api/v1/auth/countries`, and React SPA routes `/`, `/login`, `/signup`, `/app`, `/app/portfolio`, `/app/insights`, `/app/risk`, `/app/optimizer`, and `/app/assistant`.
