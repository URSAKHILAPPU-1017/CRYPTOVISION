# CRYPTO VISION — Vercel Python Bundle Size Analysis & Optimization Report

Date: 2026-12-06

---

## 1. Original Error & Root Cause

- **Vercel Error**: `[LAMBDA_SIZE_EXCEEDED]` — `Total bundle size: 626.97 MB` (standard Python Function limit: `500 MB`).
- **Root Cause**: On Linux (`platform_system == "Linux"` in Vercel's Python builder), the standard `xgboost` PyPI package (`3.4.1`, `54.9 MB` wheel / `138.33 MB` Windows unpacked) declares `nvidia-nccl-cu13; platform_system == "Linux"` (`197.0 MB` wheel) and bundles CUDA GPU binaries inside a CPU-only serverless environment. Combined with `scipy`, `pandas`, `scikit-learn`, `numpy`, `reportlab`/`PIL`, and `sqlalchemy`, the uncompressed Linux bundle reached `626.97 MB`.

### Largest Dependencies Measured

| Package | Measured Local Unpacked (`site-packages`) | PyPI Linux `x86_64` Wheel Size | Action Taken |
|---|---:|---:|---|
| `xgboost` (with CUDA + `nvidia-nccl-cu13` on Linux) | `138.33 MB` *(Windows; +`nvidia-nccl-cu13` `197.0 MB` whl on Linux)* | `54.9 MB` + `197.0 MB` | Replaced with **`xgboost-cpu>=2.1.0`** (`5.5 MB` Linux wheel; `6.46 MB` unpacked locally; zero `nvidia-nccl-cu13`) |
| `playwright` *(local E2E browser dev tool only)* | `114.20 MB` | — | Already absent from `requirements.txt` & `backend/requirements.txt` |
| `scipy` + `scipy.libs` | `130.32 MB` | `33.7 MB` | Retained for SLSQP Portfolio Optimizer; lazy-loaded per request |
| `pandas` | `52.54 MB` | `11.5 MB` | Retained for timeseries & indicators; lazy-loaded per request |
| `numpy` + `numpy.libs` | `48.51 MB` | `15.0 MB` | Retained for numerical risk/ML arrays; lazy-loaded per request |
| `scikit-learn` (`sklearn`) | `36.55 MB` | `8.7 MB` | Retained for Random Forest, Ridge & metrics; lazy-loaded per request |
| `reportlab` + `PIL` | `21.97 MB` | `1.9 MB` (`reportlab`) | Retained for PDF report export; lazy-loaded per request |
| `sqlalchemy` + `alembic` + `psycopg` | `24.38 MB` | — | Core runtime PostgreSQL/Neon ORM |

---

## 2. Optimizations Performed (Zero Features Removed)

1. **CPU-Only XGBoost (`xgboost-cpu>=2.1.0`)**: Updated [`requirements.txt`](requirements.txt) and [`backend/requirements.txt`](backend/requirements.txt) from `xgboost>=2.1.0` → `xgboost-cpu>=2.1.0`. Exposes the identical `xgboost.XGBRegressor` API with zero CUDA or `nvidia-nccl-cu13` bloat.
2. **Removed Unused `uvicorn[standard]` Extras on Vercel**: Updated root [`requirements.txt`](requirements.txt) from `uvicorn[standard]>=0.34.0` → `uvicorn>=0.34.0` (Vercel invokes the exported ASGI `app` directly without `uvloop`/`watchfiles`/`httptools`/`websockets`).
3. **Expanded `vercel.json` `excludeFiles`**: Updated [`vercel.json`](vercel.json) to exclude `{frontend/**,backend/tests/**,backend/scripts/**,backend/.venv/**,backend/venv/**,docs/**,**/*.md,**/*.db,**/.pytest_cache/**,**/__pycache__/**}` from `api/index.py`.
4. **Lazy Heavy ML / SciPy / ReportLab Imports**:
   - [`backend/app/api/v1/endpoints/intelligence.py`](backend/app/api/v1/endpoints/intelligence.py): imports `risk_service`, `optimizer_service`, `ml_service`, `news_service`, `assistant_service`, and `report_service` on demand inside endpoint handlers.
   - [`backend/app/integrations/market.py`](backend/app/integrations/market.py): imports `numpy` and `pandas` only inside `compute_technical_indicators()`.
   - [`backend/app/services/ml_service.py`](backend/app/services/ml_service.py): imports `numpy`, `pandas`, `sklearn`, and `XGBRegressor` lazily inside feature/prediction functions.
   - [`backend/app/services/report_service.py`](backend/app/services/report_service.py): imports `reportlab` lazily inside `generate_portfolio_pdf_report()`.
   - Verified empirically: importing `api.index:app` loads **`startup_heavy_modules = []`** cleanly.

---

## 3. New Estimated Bundle Size & Large Functions Evaluation

- **Original Vercel Bundle**: `626.97 MB` (exceeded `500 MB` standard limit by `126.97 MB`).
- **Removed Linux Unpacked Footprint**: Eliminating `nvidia-nccl-cu13` (`197.0 MB` compressed wheel, ~210+ MB unpacked) + replacing CUDA `xgboost` (`54.9 MB` wheel / ~138 MB unpacked) with `xgboost-cpu` (`5.5 MB` wheel / ~16 MB unpacked) removes **`~330–350 MB` uncompressed**, plus `uvicorn[standard]` extras and `excludeFiles` cleanup.
- **New Estimated Linux Bundle Size**: **`~280–320 MB` uncompressed** — **under the `500 MB` standard Python Function limit**.
- **Large Functions Option (`VERCEL_SUPPORT_LARGE_FUNCTIONS=1`)**: Per Vercel documentation, Large Functions (up to `5 GB` uncompressed on Fluid Compute) are available as an opt-in via environment variable `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` (new Fluid Compute projects are often automatically enrolled, though account eligibility is enforced server-side during build). Because switching to `xgboost-cpu` already cuts the bundle well below `500 MB`, Large Functions is **not expected to be required**, though `VERCEL_SUPPORT_LARGE_FUNCTIONS=1` remains a clean fallback if your project needs extra headroom later.

---

## 4. Verification Results

- **Backend Syntax & Pytest**: `compileall -q app scripts tests` (`0`); `pytest -v` passed **18 passed, 0 failures** (`30.21s`).
- **Live Neon Feature Suite (`verify_neon_full_stage2.py`)**: `PASS S2-01`–`PASS S2-06` passed against Neon PostgreSQL (`neondb`), verifying `/api/health`, `/api/health/database`, `/api/health/version`, OTP auth, portfolio FIFO, `xgboost-cpu` ML forecast, Risk Analysis, SLSQP Optimizer, News Sentiment, AI Assistant history, Alerts/Notifications, and two-user isolation.
- **Frontend Frozen Install & Build**: `pnpm install --frozen-lockfile` (`399ms`) and `pnpm build` (`14.66s`, `2,442` modules) exited `0`.
