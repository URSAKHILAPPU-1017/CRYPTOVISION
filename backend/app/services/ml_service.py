from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from math import sqrt
from typing import TYPE_CHECKING

from sqlalchemy.orm import Session

from app.integrations.fx import get_fx_rate
from app.integrations.market import fetch_price_history
from app.models import ModelVersion, PredictionRecord

if TYPE_CHECKING:
    import pandas as pd


def _engineer_features(df: pd.DataFrame, horizon_days: int) -> tuple[pd.DataFrame, pd.Series, list[str]]:
    import numpy as np
    work = df.copy()
    close = work['price']
    work['ret_1d'] = close.pct_change(1)
    work['ret_3d'] = close.pct_change(3)
    work['ret_7d'] = close.pct_change(7)
    work['ret_14d'] = close.pct_change(14)

    sma_7 = close.rolling(7).mean()
    sma_20 = close.rolling(20).mean()
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    macd = ema_12 - ema_26

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))

    work['sma_ratio_7'] = (close / sma_7) - 1.0
    work['sma_ratio_20'] = (close / sma_20) - 1.0
    work['macd_rel'] = macd / close
    work['rsi_14'] = rsi
    work['vol_14'] = work['ret_1d'].rolling(14).std()
    work['lag_1'] = work['ret_1d'].shift(1)
    work['lag_2'] = work['ret_1d'].shift(2)

    # Predict forward log/simple return over horizon_days (strictly no future feature leakage)
    work['target_return'] = (close.shift(-horizon_days) / close) - 1.0

    feature_cols = [
        'ret_1d', 'ret_3d', 'ret_7d', 'ret_14d',
        'sma_ratio_7', 'sma_ratio_20', 'macd_rel', 'rsi_14',
        'vol_14', 'lag_1', 'lag_2',
    ]
    clean = work.dropna(subset=feature_cols + ['target_return'])
    return clean[feature_cols], clean['target_return'], feature_cols


def generate_asset_prediction(
    asset_id: str,
    horizon_days: int,
    model_name: str,
    db: Session,
    currency: str = 'USD',
) -> dict:
    if horizon_days not in (1, 7, 30):
        raise ValueError('Supported prediction horizons are 1, 7, and 30 days.')

    fx = get_fx_rate(currency, db)
    fx_rate = float(fx.rate) if fx.rate is not None else 1.0
    effective_currency = currency.upper() if fx.rate is not None else 'USD'

    hist = fetch_price_history(asset_id, days=365, db=db)
    if len(hist.points) < 60:
        return {
            'asset_id': asset_id,
            'horizon_days': horizon_days,
            'model_name': model_name,
            'currency': effective_currency,
            'status': 'insufficient_data',
            'message': f'At least 60 daily observations are required for chronological model evaluation (received {len(hist.points)}).',
        }

    import numpy as np
    import pandas as pd
    from sklearn.metrics import mean_absolute_error, mean_squared_error
    from sklearn.preprocessing import StandardScaler

    df = pd.DataFrame([{'timestamp': p.timestamp, 'price': p.price} for p in hist.points]).sort_values('timestamp')
    X, y, feature_cols = _engineer_features(df, horizon_days)
    if len(X) < 30:
        return {
            'asset_id': asset_id,
            'horizon_days': horizon_days,
            'model_name': model_name,
            'currency': effective_currency,
            'status': 'insufficient_data',
            'message': 'Insufficient clean feature rows after indicator warm-up.',
        }

    # Strict chronological 75% / 25% split (zero shuffling, zero data leakage)
    split_idx = max(20, int(len(X) * 0.75))
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]

    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_test_scaled = scaler.transform(X_test)

    chosen = model_name.lower()
    if chosen == 'linear_regression':
        from sklearn.linear_model import Ridge
        estimator = Ridge(alpha=1.0)
        estimator.fit(X_train_scaled, y_train)
        test_pred_ret = estimator.predict(X_test_scaled)
        raw_imp = np.abs(estimator.coef_)
    elif chosen == 'random_forest':
        from sklearn.ensemble import RandomForestRegressor
        estimator = RandomForestRegressor(n_estimators=120, max_depth=5, random_state=42)
        estimator.fit(X_train, y_train)
        test_pred_ret = estimator.predict(X_test)
        raw_imp = estimator.feature_importances_
    else:
        from xgboost import XGBRegressor
        chosen = 'xgboost'
        estimator = XGBRegressor(
            n_estimators=120,
            max_depth=3,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            random_state=42,
            verbosity=0,
        )
        estimator.fit(X_train, y_train)
        test_pred_ret = estimator.predict(X_test)
        raw_imp = estimator.feature_importances_

    # Convert predicted returns to predicted prices on test window
    test_base_prices = df.loc[X_test.index, 'price'].values
    actual_future_prices = test_base_prices * (1.0 + y_test.values)
    pred_future_prices = test_base_prices * (1.0 + test_pred_ret)

    # Naive persistence baseline: tomorrow's price == today's price (0% predicted return)
    baseline_prices = test_base_prices

    mae = float(mean_absolute_error(actual_future_prices, pred_future_prices))
    rmse = float(sqrt(mean_squared_error(actual_future_prices, pred_future_prices)))
    mape = float(np.mean(np.abs((actual_future_prices - pred_future_prices) / np.maximum(actual_future_prices, 1e-9))) * 100)
    dir_acc = float(np.mean(np.sign(y_test.values) == np.sign(test_pred_ret)) * 100)

    base_mae = float(mean_absolute_error(actual_future_prices, baseline_prices))
    base_rmse = float(sqrt(mean_squared_error(actual_future_prices, baseline_prices)))

    # Retrain on full feature window to produce latest forward forecast
    latest_row_df = df.copy()
    close = latest_row_df['price']
    latest_row_df['ret_1d'] = close.pct_change(1)
    latest_row_df['ret_3d'] = close.pct_change(3)
    latest_row_df['ret_7d'] = close.pct_change(7)
    latest_row_df['ret_14d'] = close.pct_change(14)
    latest_row_df['sma_ratio_7'] = (close / close.rolling(7).mean()) - 1.0
    latest_row_df['sma_ratio_20'] = (close / close.rolling(20).mean()) - 1.0
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    latest_row_df['macd_rel'] = (ema_12 - ema_26) / close
    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    latest_row_df['rsi_14'] = 100 - (100 / (1 + (gain / loss.replace(0, np.nan))))
    latest_row_df['vol_14'] = latest_row_df['ret_1d'].rolling(14).std()
    latest_row_df['lag_1'] = latest_row_df['ret_1d'].shift(1)
    latest_row_df['lag_2'] = latest_row_df['ret_1d'].shift(2)

    X_latest = latest_row_df[feature_cols].iloc[[-1]]
    current_price_usd = float(close.iloc[-1])

    if chosen == 'linear_regression':
        full_scaler = StandardScaler()
        X_full_scaled = full_scaler.fit_transform(X)
        estimator.fit(X_full_scaled, y)
        fwd_ret = float(estimator.predict(full_scaler.transform(X_latest))[0])
    else:
        estimator.fit(X, y)
        fwd_ret = float(estimator.predict(X_latest)[0])

    # Clamp extreme outlier predictions gently to realistic bounds while preserving signal
    fwd_ret = max(-0.6, min(0.8, fwd_ret))
    pred_price_usd = current_price_usd * (1.0 + fwd_ret)
    residual_std = float(np.std(actual_future_prices - pred_future_prices))
    lower_usd = max(0.0, pred_price_usd - 1.28 * residual_std)
    upper_usd = pred_price_usd + 1.28 * residual_std

    imp_sum = float(np.sum(raw_imp)) or 1.0
    feat_importance = {
        col: round(float(val / imp_sum) * 100, 2)
        for col, val in sorted(zip(feature_cols, raw_imp), key=lambda x: x[1], reverse=True)
    }

    now = datetime.now(timezone.utc)
    version_tag = f'{chosen}-h{horizon_days}-{now.strftime("%Y%m%d%H%M")}'
    mv = ModelVersion(
        asset_id=asset_id,
        model_name=chosen,
        version_tag=version_tag,
        horizon_days=horizon_days,
        mae=round(mae, 4),
        rmse=round(rmse, 4),
        mape=round(mape, 2),
        directional_accuracy=round(dir_acc, 2),
        baseline_mae=round(base_mae, 4),
        baseline_rmse=round(base_rmse, 4),
        feature_importance_json=json.dumps(feat_importance),
        training_window_days=len(df),
        trained_at=now,
    )
    db.add(mv)
    db.flush()

    pred_rec = PredictionRecord(
        model_version_id=mv.id,
        asset_id=asset_id,
        horizon_days=horizon_days,
        current_price_usd=current_price_usd,
        predicted_price_usd=pred_price_usd,
        lower_bound_usd=lower_usd,
        upper_bound_usd=upper_usd,
        predicted_return_pct=round(fwd_ret * 100, 2),
        predicted_at=now,
        target_date=now + timedelta(days=horizon_days),
    )
    db.add(pred_rec)
    db.commit()

    chart_points = [
        {
            'date': df.loc[idx, 'timestamp'].strftime('%Y-%m-%d'),
            'actual': round(float(act) * fx_rate, 2),
            'predicted': round(float(prd) * fx_rate, 2),
        }
        for idx, act, prd in zip(X_test.index[-30:], actual_future_prices[-30:], pred_future_prices[-30:])
    ]

    return {
        'asset_id': asset_id,
        'horizon_days': horizon_days,
        'model_name': chosen,
        'version_tag': version_tag,
        'currency': effective_currency,
        'status': 'computed',
        'current_price': round(current_price_usd * fx_rate, 2),
        'predicted_price': round(pred_price_usd * fx_rate, 2),
        'lower_bound': round(lower_usd * fx_rate, 2),
        'upper_bound': round(upper_usd * fx_rate, 2),
        'predicted_return_pct': round(fwd_ret * 100, 2),
        'trained_at': now.isoformat(),
        'target_date': (now + timedelta(days=horizon_days)).isoformat(),
        'evaluation': {
            'mae': round(mae * fx_rate, 2),
            'rmse': round(rmse * fx_rate, 2),
            'mape_pct': round(mape, 2),
            'directional_accuracy_pct': round(dir_acc, 2),
            'baseline_mae': round(base_mae * fx_rate, 2),
            'baseline_rmse': round(base_rmse * fx_rate, 2),
            'beats_baseline_mae': mae < base_mae,
            'test_samples': len(X_test),
            'train_samples': len(X_train),
        },
        'feature_importance': feat_importance,
        'validation_chart': chart_points,
        'limitations': (
            'Experimental statistical forecast trained chronologically on historical market prices and technical indicators. '
            'Evaluated out-of-sample against a naive persistence baseline. Cryptocurrency markets are volatile and non-stationary; '
            'this output is not financial advice or a guaranteed future price.'
        ),
    }
