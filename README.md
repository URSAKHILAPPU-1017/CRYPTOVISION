# CRYPTO VISION

**"See the Market. Understand the Risk. Invest with Intelligence."**

A full-stack cryptocurrency portfolio management and financial intelligence platform powered by React, TypeScript, Vite, Python FastAPI, SQLAlchemy 2.x, Alembic, and Neon PostgreSQL.

---

## 🚀 Project Links

- **Live Application:** [CRYPTO VISION – Production](https://cryptovision-eta.vercel.app/)
- **GitHub Repository:** [URSAKHILAPPU-1017/CRYPTOVISION](https://github.com/URSAKHILAPPU-1017/CRYPTOVISION)

---

## Key Features

- **Authentication & Email OTP Verification:** Argon2id password hashing, 6-digit cryptographically secure Email OTP, HMAC-SHA256 OTP hashes, 5-minute expiration, 60-second resend cooldown, attempt limits, HttpOnly access and refresh cookies, CSRF double-submit protection, session management, and two-user data isolation.

- **Market Data:** Real CoinGecko cryptocurrency prices, market capitalization, 24-hour volume, price changes, rankings, trending coins, gainers and losers, historical price series, cache timestamps, and stale-data fallbacks.

- **Multi-Portfolio Management & FIFO Accounting:** Multi-portfolio CRUD, Buy/Sell/Transfer transactions, transaction editing and deletion, CSV import/export, Decimal precision, partial sales, fee accounting, realized/unrealized P&L, and allocation analytics.

- **Multi-Currency Conversion:** Live ExchangeRate-API conversion across `USD`, `INR`, `GBP`, `EUR`, `JPY`, `AED`, `CAD`, `AUD`, and `SGD`, without modifying stored transaction amounts.

- **AI/ML Price Predictions:** Chronological feature engineering using SMA, EMA, RSI, MACD, volatility, and lag returns. Linear Regression, Random Forest, and XGBoost models with walk-forward out-of-sample evaluation using MAE, RMSE, MAPE, and directional accuracy across 1D, 7D, and 30D horizons.

- **Risk Analysis & Portfolio Optimization:** Volatility, Sharpe Ratio, Sortino Ratio, Maximum Drawdown, Beta, VaR/CVaR, HHI concentration, diversification ratio, correlation heatmaps, stress tests, and SciPy SLSQP efficient frontier optimization (`max_sharpe` / `min_volatility`).

- **News, Sentiment, AI Assistant, Alerts & Reports:** News aggregation, lexicon-based sentiment analysis, Portfolio Doctor diagnostics, user-scoped AI Assistant with persistent conversation history, price and portfolio alerts, notifications, investment Goal Planner, and downloadable ReportLab PDF reports.

---

## Technology Stack

### Frontend
- React 18
- TypeScript
- Vite
- Tailwind CSS
- React Router
- Axios
- Recharts
- Framer Motion
- Lucide React

### Backend
- Python 3.10+
- FastAPI
- Pydantic v2
- SQLAlchemy 2.x
- Alembic
- psycopg[binary]
- argon2-cffi
- python-jose
- httpx
- Pandas
- NumPy
- SciPy
- Scikit-learn
- XGBoost CPU
- ReportLab

### Database
- PostgreSQL
- Neon PostgreSQL (Cloud Database)
- SQLAlchemy ORM
- Alembic Database Migrations

### Deployment
- GitHub
- Vercel Multi-Service Deployment
- Neon PostgreSQL

---

## Project Structure

```text
CRYPTOVISION/
├── vercel.json                # Multi-Service Vercel configuration
├── frontend/                  # React + TypeScript + Vite frontend
│   ├── src/                   # Pages, components, contexts, typed API client
│   ├── vercel.json            # Frontend SPA rewrite fallback
│   ├── package.json
│   └── .env.example
├── backend/                   # Python FastAPI backend
│   ├── app/                   # API endpoints, services, integrations, workers
│   ├── migrations/            # Alembic schema revisions
│   ├── scripts/               # Database and email diagnostics
│   ├── tests/                 # Automated pytest suite
│   ├── Dockerfile
│   ├── requirements.txt       # Production dependencies
│   └── requirements-dev.txt   # Development and testing dependencies
├── docs/                      # Architecture and methodology notes
├── .gitignore
├── .env.example
├── DATABASE_ARCHITECTURE.md
├── VERCEL_DEPLOYMENT_PREPARATION.md
├── PROJECT_CLEANUP_AUDIT.md
├── PROJECT_VERIFICATION_REPORT.md
└── API_DOCUMENTATION.md
