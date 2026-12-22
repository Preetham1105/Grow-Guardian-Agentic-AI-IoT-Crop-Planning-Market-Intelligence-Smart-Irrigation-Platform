"""
ML-based Price Trend Analysis & Forecasting (Pandas, NumPy, Scikit-learn).
Strictly separates historical API facts from statistical forecasts.
Only emits future price estimates when sufficient historical dates (>= 7 reporting days) exist.
"""
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score

from app.services.mandi_service import fetch_mandi_history


MIN_HISTORY_DAYS_FOR_FORECAST = 7


def _time_features(indices: np.ndarray) -> np.ndarray:
    t = indices.astype(float)
    return np.column_stack(
        [
            t,
            np.sin(2.0 * np.pi * t / 7.0),
            np.cos(2.0 * np.pi * t / 7.0),
            np.sin(2.0 * np.pi * t / 15.0),
            np.cos(2.0 * np.pi * t / 15.0),
        ]
    )


def analyze_price_series(
    commodity: str,
    state: str,
    series: List[Dict[str, Any]],
) -> Dict[str, Any]:
    if not series:
        return {
            "commodity": commodity,
            "state": state,
            "sufficient_history": False,
            "history_days": 0,
            "historical_avg_modal_price": None,
            "latest_modal_price": None,
            "latest_date": None,
            "min_observed_price": None,
            "max_observed_price": None,
            "price_change_pct": None,
            "trend_direction": "unavailable",
            "model_name": "Scikit-learn Ridge Trend Regressor",
            "confidence_r2": None,
            "mae_rupees": None,
            "forecasts": [],
            "disclaimer": "No historical mandi data available from API. Predictions cannot be generated.",
        }

    df = pd.DataFrame(series)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    y = df["modal_price"].to_numpy(dtype=float)
    n = len(df)
    hist_avg = round(float(np.mean(y)), 2)
    latest_p = round(float(y[-1]), 2)
    latest_d = df["date"].iloc[-1].date().isoformat()
    min_obs = round(float(np.min(y)), 2)
    max_obs = round(float(np.max(y)), 2)
    pct_change = round(((y[-1] - y[0]) / y[0]) * 100.0, 2) if n >= 2 and y[0] > 0 else 0.0

    if n < MIN_HISTORY_DAYS_FOR_FORECAST:
        return {
            "commodity": commodity,
            "state": state,
            "sufficient_history": False,
            "history_days": n,
            "historical_avg_modal_price": hist_avg,
            "latest_modal_price": latest_p,
            "latest_date": latest_d,
            "min_observed_price": min_obs,
            "max_observed_price": max_obs,
            "price_change_pct": pct_change,
            "trend_direction": "increasing" if pct_change > 2 else ("decreasing" if pct_change < -2 else "stable"),
            "model_name": "Scikit-learn Ridge Trend Regressor",
            "confidence_r2": None,
            "mae_rupees": None,
            "forecasts": [],
            "disclaimer": (
                f"Only {n} historical reporting days returned (minimum {MIN_HISTORY_DAYS_FOR_FORECAST} days required). "
                "Future price predictions withheld until sufficient history exists."
            ),
        }

    t_idx = np.arange(n)
    X = _time_features(t_idx)

    val_count = max(2, int(round(n * 0.25)))
    X_tr, X_val = X[:-val_count], X[-val_count:]
    y_tr, y_val = y[:-val_count], y[-val_count:]

    val_model = Ridge(alpha=2.0)
    val_model.fit(X_tr, y_tr)
    val_preds = val_model.predict(X_val)

    mae = round(float(mean_absolute_error(y_val, val_preds)), 1)
    r2_raw = float(r2_score(y_val, val_preds)) if np.std(y_val) > 1e-6 else 0.5
    r2_score_val = round(max(0.0, min(0.99, r2_raw)), 3)

    final_model = Ridge(alpha=2.0)
    final_model.fit(X, y)

    forecasts = []
    for horizon in (7, 15, 30):
        pred_val = float(final_model.predict(_time_features(np.array([n - 1 + horizon])))[0])
        pred_val = max(200.0, round(pred_val, 1))
        margin = round(max(50.0, mae * (1.25 + horizon / 30.0)), 1)
        delta_pct = round(((pred_val - latest_p) / latest_p) * 100.0, 2) if latest_p > 0 else 0.0
        forecasts.append(
            {
                "horizon_days": horizon,
                "estimated_modal_price": pred_val,
                "estimated_price_per_kg": round(pred_val / 100.0, 2),
                "lower_bound": max(150.0, round(pred_val - margin, 1)),
                "upper_bound": round(pred_val + margin, 1),
                "pct_change_vs_latest": delta_pct,
            }
        )

    trend_dir = (
        "increasing"
        if forecasts[-1]["pct_change_vs_latest"] > 2.5
        else ("decreasing" if forecasts[-1]["pct_change_vs_latest"] < -2.5 else "stable")
    )

    return {
        "commodity": commodity,
        "state": state,
        "sufficient_history": True,
        "history_days": n,
        "historical_avg_modal_price": hist_avg,
        "latest_modal_price": latest_p,
        "latest_date": latest_d,
        "min_observed_price": min_obs,
        "max_observed_price": max_obs,
        "price_change_pct": pct_change,
        "trend_direction": trend_dir,
        "model_name": "Scikit-learn Ridge Seasonal Trend Regressor",
        "confidence_r2": r2_score_val,
        "mae_rupees": mae,
        "forecasts": forecasts,
        "disclaimer": (
            "ESTIMATE ONLY: Forecasts are Scikit-learn statistical projections built from retrieved historical APMC dates "
            "and are NOT guaranteed future market prices."
        ),
    }


async def predict_mandi_prices(
    commodity: str = "Tomato",
    state: str = "Karnataka",
    district: str | None = None,
    market: str | None = None,
    days: int = 30,
) -> Dict[str, Any]:
    history = await fetch_mandi_history(
        commodity=commodity,
        state=state,
        district=district,
        market=market,
        days=days,
    )
    analysis = analyze_price_series(commodity, state, history["series"])
    return {
        **analysis,
        "historical_series": history["series"],
        "errors_summary": history.get("errors_summary", []),
    }
