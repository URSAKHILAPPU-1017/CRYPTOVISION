from datetime import datetime, timezone
import json
from math import sqrt

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.integrations.market import fetch_price_history
from app.models import Portfolio, RiskSnapshot, User
from app.services.portfolio_service import build_portfolio_summary

TRADING_DAYS = 365
RISK_FREE_ANNUAL = 0.04


def _build_return_matrix(asset_ids: list[str], window_days: int, db: Session) -> pd.DataFrame:
    series_map: dict[str, pd.Series] = {}
    for aid in set(asset_ids + ['bitcoin']):
        hist = fetch_price_history(aid, window_days, db)
        if len(hist.points) < 10:
            continue
        idx = pd.to_datetime([p.timestamp.strftime('%Y-%m-%d') for p in hist.points])
        vals = [p.price for p in hist.points]
        s = pd.Series(vals, index=idx).groupby(level=0).last().sort_index()
        series_map[aid] = s

    if not series_map:
        return pd.DataFrame()
    prices_df = pd.DataFrame(series_map).dropna(how='all').ffill().dropna()
    if len(prices_df) < 10:
        return pd.DataFrame()
    return prices_df.pct_change().dropna()


def compute_portfolio_risk(
    portfolio: Portfolio,
    user: User,
    db: Session,
    window_days: int = 90,
    custom_shocks: dict[str, float] | None = None,
) -> dict:
    summary = build_portfolio_summary(portfolio, user, db, target_currency=user.currency)
    holdings = summary['holdings']
    if not holdings:
        return {
            'portfolio_id': portfolio.id,
            'status': 'empty',
            'risk_score': 0,
            'risk_label': 'No active exposure',
            'window_days': window_days,
            'metrics': None,
            'correlation_matrix': [],
            'drawdown_series': [],
            'volatility_series': [],
            'stress_tests': [],
            'assumptions': [
                'Add at least one holding to compute historical volatility, drawdown, VaR, and correlation metrics.'
            ],
        }

    asset_ids = [h['asset_id'] for h in holdings]
    weights_map = {h['asset_id']: (h['allocation_pct'] / 100.0) for h in holdings}
    returns_df = _build_return_matrix(asset_ids, window_days, db)

    valid_assets = [aid for aid in asset_ids if aid in returns_df.columns]
    if returns_df.empty or not valid_assets:
        hhi = sum((w ** 2) for w in weights_map.values())
        return {
            'portfolio_id': portfolio.id,
            'status': 'insufficient_history',
            'risk_score': min(100, int(round(hhi * 100))),
            'risk_label': 'Concentration only (historical prices unavailable)',
            'window_days': window_days,
            'metrics': {
                'annualized_volatility_pct': None,
                'sharpe_ratio': None,
                'sortino_ratio': None,
                'max_drawdown_pct': None,
                'var_95_daily_pct': None,
                'cvar_95_daily_pct': None,
                'beta_vs_btc': None,
                'hhi_concentration': round(hhi, 4),
                'effective_assets': round(1.0 / hhi, 2) if hhi > 0 else 0.0,
                'diversification_ratio': None,
            },
            'correlation_matrix': [],
            'drawdown_series': [],
            'volatility_series': [],
            'stress_tests': _run_stress_tests(holdings, custom_shocks),
            'assumptions': [
                'Historical CoinGecko price series was unavailable for one or more holdings.',
                f'Herfindahl-Hirschman concentration index computed from live portfolio weights.',
            ],
        }

    raw_weights = np.array([weights_map[aid] for aid in valid_assets], dtype=float)
    if raw_weights.sum() > 0:
        raw_weights = raw_weights / raw_weights.sum()
    else:
        raw_weights = np.ones(len(valid_assets)) / len(valid_assets)

    asset_rets = returns_df[valid_assets]
    port_rets = asset_rets.values @ raw_weights
    port_series = pd.Series(port_rets, index=asset_rets.index)

    ann_vol = float(port_series.std(ddof=1) * sqrt(TRADING_DAYS))
    ann_return = float(port_series.mean() * TRADING_DAYS)
    sharpe = (ann_return - RISK_FREE_ANNUAL) / ann_vol if ann_vol > 1e-9 else 0.0

    downside = port_series[port_series < 0]
    downside_dev = float(downside.std(ddof=1) * sqrt(TRADING_DAYS)) if len(downside) >= 2 else ann_vol
    sortino = (ann_return - RISK_FREE_ANNUAL) / downside_dev if downside_dev > 1e-9 else 0.0

    cum_curve = (1 + port_series).cumprod()
    running_max = cum_curve.cummax()
    drawdown = (cum_curve / running_max) - 1.0
    max_dd = float(drawdown.min())

    var_95 = float(np.percentile(port_series, 5))
    tail = port_series[port_series <= var_95]
    cvar_95 = float(tail.mean()) if len(tail) > 0 else var_95

    beta_btc = None
    if 'bitcoin' in returns_df.columns:
        btc_rets = returns_df['bitcoin'].values
        btc_var = float(np.var(btc_rets, ddof=1))
        if btc_var > 1e-12:
            cov = float(np.cov(port_rets, btc_rets, ddof=1)[0, 1])
            beta_btc = cov / btc_var

    hhi = float(np.sum(raw_weights ** 2))
    effective_assets = float(1.0 / hhi) if hhi > 0 else 1.0
    individual_vols = asset_rets.std(ddof=1).values * sqrt(TRADING_DAYS)
    weighted_vol_sum = float(np.sum(raw_weights * individual_vols))
    diversification_ratio = (weighted_vol_sum / ann_vol) if ann_vol > 1e-9 else 1.0

    # Transparent composite risk score (0-100): volatility (45%), max drawdown (30%), concentration (25%)
    vol_component = min(1.0, ann_vol / 1.2) * 45.0
    dd_component = min(1.0, abs(max_dd) / 0.65) * 30.0
    conc_component = min(1.0, hhi) * 25.0
    risk_score = max(1, min(99, int(round(vol_component + dd_component + conc_component))))

    if risk_score < 35:
        risk_label = 'Low-to-moderate exposure'
    elif risk_score < 65:
        risk_label = 'Moderate exposure'
    else:
        risk_label = 'Elevated exposure'

    corr_df = asset_rets.corr().fillna(0.0)
    symbol_map = {h['asset_id']: h['symbol'] for h in holdings}
    correlation_matrix = [
        {
            'asset': symbol_map.get(r_id, r_id),
            'values': {symbol_map.get(c_id, c_id): round(float(corr_df.loc[r_id, c_id]), 3) for c_id in valid_assets},
        }
        for r_id in valid_assets
    ]

    rolling_vol = port_series.rolling(14).std() * sqrt(TRADING_DAYS) * 100
    drawdown_series = [
        {'date': idx.strftime('%Y-%m-%d'), 'drawdown_pct': round(float(val) * 100, 2)}
        for idx, val in drawdown.tail(60).items()
    ]
    volatility_series = [
        {'date': idx.strftime('%Y-%m-%d'), 'volatility_pct': round(float(val), 2)}
        for idx, val in rolling_vol.dropna().tail(60).items()
    ]

    stress_tests = _run_stress_tests(holdings, custom_shocks)

    metrics = {
        'annualized_volatility_pct': round(ann_vol * 100, 2),
        'annualized_return_pct': round(ann_return * 100, 2),
        'sharpe_ratio': round(sharpe, 3),
        'sortino_ratio': round(sortino, 3),
        'max_drawdown_pct': round(max_dd * 100, 2),
        'var_95_daily_pct': round(var_95 * 100, 2),
        'cvar_95_daily_pct': round(cvar_95 * 100, 2),
        'beta_vs_btc': round(beta_btc, 3) if beta_btc is not None else None,
        'hhi_concentration': round(hhi, 4),
        'effective_assets': round(effective_assets, 2),
        'diversification_ratio': round(diversification_ratio, 3),
    }
    assumptions = [
        f'Historical window: trailing {window_days} days of daily CoinGecko USD close prices ({len(port_series)} return observations).',
        f'Annualization uses {TRADING_DAYS} crypto calendar days/year; Sharpe and Sortino use {RISK_FREE_ANNUAL * 100:.1f}% annual risk-free rate.',
        'VaR (95%) and CVaR (Expected Shortfall) use empirical historical daily return quantiles with current portfolio weights.',
        'Composite score = 45% annualized volatility + 30% max drawdown + 25% HHI concentration.',
    ]

    db.add(
        RiskSnapshot(
            user_id=user.id,
            portfolio_id=portfolio.id,
            risk_score=risk_score,
            metrics_json=json.dumps(metrics),
            assumptions_json=json.dumps(assumptions),
        )
    )
    db.commit()

    return {
        'portfolio_id': portfolio.id,
        'currency': summary['currency'],
        'total_value': summary['total_value'],
        'status': 'computed',
        'risk_score': risk_score,
        'risk_label': risk_label,
        'window_days': window_days,
        'computed_at': datetime.now(timezone.utc).isoformat(),
        'metrics': metrics,
        'correlation_matrix': correlation_matrix,
        'drawdown_series': drawdown_series,
        'volatility_series': volatility_series,
        'stress_tests': stress_tests,
        'assumptions': assumptions,
    }


def _run_stress_tests(holdings: list[dict], custom_shocks: dict[str, float] | None = None) -> list[dict]:
    total_val = sum((h.get('market_value') or 0.0) for h in holdings)
    if total_val <= 0:
        return []

    scenarios = [
        {'name': 'BTC -10% Shock', 'description': 'Bitcoin drops 10%; correlated altcoins experience 12% spillover.', 'shocks': {'bitcoin': -0.10}, 'default_spillover': -0.12},
        {'name': 'ETH -15% Shock', 'description': 'Ethereum drops 15%; smart-contract assets drop 15%, BTC drops 8%.', 'shocks': {'ethereum': -0.15, 'bitcoin': -0.08}, 'default_spillover': -0.15},
        {'name': 'Broad Market -20% Drawdown', 'description': 'All crypto holdings decline 20% uniformly.', 'shocks': {}, 'default_spillover': -0.20},
    ]
    if custom_shocks:
        scenarios.append({
            'name': 'Custom Stress Scenario',
            'description': 'User-defined percentage shocks applied to selected holdings.',
            'shocks': {k: v / 100.0 for k, v in custom_shocks.items()},
            'default_spillover': 0.0,
        })

    results: list[dict] = []
    for sc in scenarios:
        impact = 0.0
        for h in holdings:
            mv = h.get('market_value') or 0.0
            aid = h['asset_id']
            shock = sc['shocks'].get(aid, sc['default_spillover'])
            impact += mv * shock
        results.append({
            'name': sc['name'],
            'description': sc['description'],
            'estimated_impact': round(impact, 2),
            'estimated_impact_pct': round((impact / total_val) * 100, 2),
            'projected_value': round(max(0.0, total_val + impact), 2),
        })
    return results
