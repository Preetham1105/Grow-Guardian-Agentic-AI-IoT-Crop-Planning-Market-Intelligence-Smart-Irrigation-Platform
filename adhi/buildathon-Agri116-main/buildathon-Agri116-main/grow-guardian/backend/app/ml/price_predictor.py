"""
Machine Learning Vegetable Price Prediction using Python, Pandas, NumPy, and Scikit-learn.
Predicts 7-day, 15-day, and 30-day modal price projections ONLY when sufficient historical
data (>= 14 daily points) is available.
"""
from datetime import date, timedelta
from typing import List

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score

from app.core.firebase_client import rtdb
from app.schemas.models import PriceHorizonPrediction, PricePredictionResponse
from app.services.market_service import _ensure_historical_cache_seeded


MIN_HISTORY_POINTS = 14


def _build_features(day_indices: np.ndarray) -> np.ndarray:
    """Deterministic time-series regression features (trend + weekly & bi-weekly harmonics)."""
    t = day_indices.astype(float)
    return np.column_stack(
        [
            t,
            np.sin(2.0 * np.pi * t / 7.0),
            np.cos(2.0 * np.pi * t / 7.0),
            np.sin(2.0 * np.pi * t / 14.0),
            np.cos(2.0 * np.pi * t / 14.0),
            np.sin(2.0 * np.pi * t / 30.0),
            np.cos(2.0 * np.pi * t / 30.0),
        ]
    )


def predict_vegetable_prices(
    vegetable: str,
    market: str = "Mandya",
    persist_to_firebase: bool = True,
) -> PricePredictionResponse:
    hist_map = _ensure_historical_cache_seeded()
    raw_rows = hist_map.get(vegetable, [])

    m_low = market.lower().strip()
    mkt_rows = [
        r for r in raw_rows
        if m_low in str(r.get("market_name", "")).lower() or m_low in str(r.get("district", "")).lower()
    ]
    if not mkt_rows:
        mkt_rows = raw_rows

    if not mkt_rows:
        return PricePredictionResponse(
            vegetable=vegetable,
            market_name=market,
            sufficient_history=False,
            history_points_used=0,
            trend_direction="insufficient_data",
            model_name="Scikit-learn Ridge Time-Series Regressor",
            disclaimer="Insufficient historical price records (< 14 days). Predictions withheld.",
        )

    df = pd.DataFrame(mkt_rows)
    df["arrival_date"] = pd.to_datetime(df["arrival_date"])
    df = (
        df.groupby("arrival_date", as_index=False)["modal_price_quintal"]
        .mean()
        .sort_values("arrival_date")
        .reset_index(drop=True)
    )

    n_points = len(df)
    latest_price = round(float(df["modal_price_quintal"].iloc[-1]), 1)
    latest_date_str = df["arrival_date"].iloc[-1].date().isoformat()

    if n_points < MIN_HISTORY_POINTS:
        return PricePredictionResponse(
            vegetable=vegetable,
            market_name=market,
            sufficient_history=False,
            history_points_used=n_points,
            latest_modal_price=latest_price,
            latest_date=latest_date_str,
            trend_direction="insufficient_data",
            model_name="Scikit-learn Ridge Time-Series Regressor",
            disclaimer=(
                f"Only {n_points} days of history found (minimum {MIN_HISTORY_POINTS} days required). "
                "Predictions withheld until sufficient historical data is collected."
            ),
        )

    t_all = np.arange(n_points)
    X_all = _build_features(t_all)
    y_all = df["modal_price_quintal"].to_numpy(dtype=float)

    # Validation split (last 20% or >= 5 points) to compute genuine confidence metrics
    val_size = max(5, int(round(n_points * 0.2)))
    X_train, X_val = X_all[:-val_size], X_all[-val_size:]
    y_train, y_val = y_all[:-val_size], y_all[-val_size:]

    val_model = Ridge(alpha=1.5)
    val_model.fit(X_train, y_train)
    val_preds = val_model.predict(X_val)

    mae = round(float(mean_absolute_error(y_val, val_preds)), 1)
    r2_raw = float(r2_score(y_val, val_preds)) if np.std(y_val) > 1e-6 else 0.5
    r2_bounded = round(max(0.0, min(0.99, r2_raw)), 3)

    # Fit final model on full historical window
    final_model = Ridge(alpha=1.5)
    final_model.fit(X_all, y_all)

    horizons: List[PriceHorizonPrediction] = []
    for h_days in (7, 15, 30):
        future_idx = np.array([n_points - 1 + h_days])
        pred_val = float(final_model.predict(_build_features(future_idx))[0])
        pred_val = max(300.0, round(pred_val, 1))
        margin = round(max(60.0, mae * (1.2 + h_days / 30.0)), 1)
        pct_change = round(((pred_val - latest_price) / latest_price) * 100.0, 2) if latest_price > 0 else 0.0
        horizons.append(
            PriceHorizonPrediction(
                horizon_days=h_days,
                predicted_modal_price=pred_val,
                lower_bound_price=max(250.0, round(pred_val - margin, 1)),
                upper_bound_price=round(pred_val + margin, 1),
                pct_change_from_latest=pct_change,
            )
        )

    slope_30d = horizons[-1].pct_change_from_latest
    trend_dir = "increasing" if slope_30d > 2.5 else ("decreasing" if slope_30d < -2.5 else "stable")

    result = PricePredictionResponse(
        vegetable=vegetable,
        market_name=market,
        sufficient_history=True,
        history_points_used=n_points,
        latest_modal_price=latest_price,
        latest_date=latest_date_str,
        trend_direction=trend_dir,
        model_name="Scikit-learn Ridge Seasonal Time-Series Regressor",
        confidence_r2=r2_bounded,
        mae_rupees=mae,
        horizons=horizons,
        disclaimer=(
            "ESTIMATE ONLY: Projected prices are Scikit-learn statistical estimates derived from historical mandi "
            "series and seasonal harmonics. Actual future APMC market prices depend on weather, arrivals, and demand."
        ),
    )

    if persist_to_firebase:
        safe_veg = vegetable.replace(" ", "_")
        rtdb.set(f"price_predictions/{safe_veg}", result.model_dump())

    return result
