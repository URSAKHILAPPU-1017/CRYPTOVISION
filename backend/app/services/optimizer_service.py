from datetime import datetime, timezone
import json
from math import sqrt

import numpy as np
from scipy.optimize import minimize
from sqlalchemy.orm import Session

from app.models import OptimizationRun, Portfolio, User
from app.services.portfolio_service import build_portfolio_summary
from app.services.risk_service import RISK_FREE_ANNUAL, TRADING_DAYS, _build_return_matrix


def optimize_portfolio(
    portfolio: Portfolio,
    user: User,
    db: Session,
    objective: str = 'max_sharpe',
    min_weight: float = 0.0,
    max_weight: float = 0.7,
    window_days: int = 90,
) -> dict:
    summary = build_portfolio_summary(portfolio, user, db, target_currency=user.currency)
    holdings = summary['holdings']
    if len(holdings) < 2:
        return {
            'portfolio_id': portfolio.id,
            'status': 'insufficient_assets',
            'message': 'Portfolio optimization requires at least 2 active holdings.',
            'allocations': [],
            'efficient_frontier': [],
            'assumptions': [],
        }

    asset_ids = [h['asset_id'] for h in holdings]
    returns_df = _build_return_matrix(asset_ids, window_days, db)
    valid_assets = [aid for aid in asset_ids if aid in returns_df.columns]
    if len(valid_assets) < 2 or len(returns_df) < 15:
        return {
            'portfolio_id': portfolio.id,
            'status': 'insufficient_history',
            'message': 'Insufficient overlapping historical data to run mean-variance optimization.',
            'allocations': [],
            'efficient_frontier': [],
            'assumptions': [],
        }

    rets = returns_df[valid_assets]
    mean_returns = rets.mean().values * TRADING_DAYS
    cov_matrix = rets.cov().values * TRADING_DAYS
    n = len(valid_assets)

    effective_min = min(min_weight, 1.0 / n)
    effective_max = max(max_weight, 1.0 / n)
    bounds = tuple((effective_min, effective_max) for _ in range(n))
    constraints = ({'type': 'eq', 'fun': lambda w: np.sum(w) - 1.0},)
    init_w = np.ones(n) / n

    def port_stats(w: np.ndarray) -> tuple[float, float, float]:
        ret = float(np.dot(w, mean_returns))
        vol = float(sqrt(max(1e-12, float(w.T @ cov_matrix @ w))))
        sharpe = (ret - RISK_FREE_ANNUAL) / vol if vol > 1e-9 else 0.0
        return ret, vol, sharpe

    min_vol_res = minimize(lambda w: port_stats(w)[1], init_w, method='SLSQP', bounds=bounds, constraints=constraints)
    max_sharpe_res = minimize(lambda w: -port_stats(w)[2], init_w, method='SLSQP', bounds=bounds, constraints=constraints)

    chosen_res = min_vol_res if objective == 'min_volatility' else max_sharpe_res
    opt_w = chosen_res.x if chosen_res.success else init_w
    opt_w = np.clip(opt_w, 0, 1)
    opt_w = opt_w / opt_w.sum()

    opt_ret, opt_vol, opt_sharpe = port_stats(opt_w)

    holding_by_id = {h['asset_id']: h for h in holdings}
    current_w = np.array([holding_by_id[aid]['allocation_pct'] / 100.0 for aid in valid_assets], dtype=float)
    if current_w.sum() > 0:
        current_w = current_w / current_w.sum()
    cur_ret, cur_vol, cur_sharpe = port_stats(current_w)

    total_value = float(summary['total_value'] or 0.0)
    allocations = []
    for idx, aid in enumerate(valid_assets):
        h = holding_by_id[aid]
        cur_pct = round(float(current_w[idx] * 100), 2)
        target_pct = round(float(opt_w[idx] * 100), 2)
        delta_pct = round(target_pct - cur_pct, 2)
        allocations.append({
            'asset_id': aid,
            'symbol': h['symbol'],
            'name': h['name'],
            'current_weight_pct': cur_pct,
            'target_weight_pct': target_pct,
            'rebalance_delta_pct': delta_pct,
            'rebalance_amount': round(total_value * (delta_pct / 100.0), 2),
        })

    # Efficient frontier sample
    frontier: list[dict] = []
    min_r, _, _ = port_stats(min_vol_res.x if min_vol_res.success else init_w)
    max_r = float(np.max(mean_returns))
    if max_r > min_r:
        for target_r in np.linspace(min_r, max_r, 12):
            cons = (
                {'type': 'eq', 'fun': lambda w: np.sum(w) - 1.0},
                {'type': 'eq', 'fun': lambda w, tr=target_r: np.dot(w, mean_returns) - tr},
            )
            res = minimize(lambda w: port_stats(w)[1], init_w, method='SLSQP', bounds=bounds, constraints=cons)
            if res.success:
                fr_ret, fr_vol, fr_sharpe = port_stats(res.x)
                frontier.append({
                    'expected_return_pct': round(fr_ret * 100, 2),
                    'expected_volatility_pct': round(fr_vol * 100, 2),
                    'sharpe_ratio': round(fr_sharpe, 3),
                })

    result = {
        'portfolio_id': portfolio.id,
        'currency': summary['currency'],
        'status': 'computed',
        'objective': objective,
        'window_days': window_days,
        'constraints': {'min_weight_pct': round(effective_min * 100, 1), 'max_weight_pct': round(effective_max * 100, 1)},
        'current_portfolio': {
            'expected_return_pct': round(cur_ret * 100, 2),
            'expected_volatility_pct': round(cur_vol * 100, 2),
            'sharpe_ratio': round(cur_sharpe, 3),
        },
        'optimized_portfolio': {
            'expected_return_pct': round(opt_ret * 100, 2),
            'expected_volatility_pct': round(opt_vol * 100, 2),
            'sharpe_ratio': round(opt_sharpe, 3),
        },
        'allocations': allocations,
        'efficient_frontier': frontier,
        'computed_at': datetime.now(timezone.utc).isoformat(),
        'assumptions': [
            f'Mean-variance optimization (SLSQP) computed over trailing {window_days} days of daily CoinGecko returns.',
            f'Risk-free rate assumed at {RISK_FREE_ANNUAL * 100:.1f}% annualized; weights bounded between {effective_min * 100:.1f}% and {effective_max * 100:.1f}%.',
            'Historical expected returns and covariances do not guarantee future performance.',
        ],
    }

    db.add(
        OptimizationRun(
            user_id=user.id,
            portfolio_id=portfolio.id,
            objective=objective,
            result_json=json.dumps(result),
        )
    )
    db.commit()
    return result
