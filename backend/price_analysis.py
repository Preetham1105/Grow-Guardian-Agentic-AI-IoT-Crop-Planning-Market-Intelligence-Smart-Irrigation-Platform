"""Pandas / NumPy / Scikit-learn historical vegetable price analytics & forecasting."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date as date_cls
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from backend.mandi_service import (
    fetch_mandi_commodities,
    fetch_mandi_history,
    fetch_mandi_prices,
)

KEY_VEGETABLES: tuple[str, ...] = (
    "Tomato",
    "Onion",
    "Potato",
    "Beans",
    "Cabbage",
    "Cauliflower",
    "Carrot",
    "Brinjal",
    "Green Chilli",
    "Dry Chillies",
    "Cucumbar(Kheera)",
    "Capsicum",
    "Ladies Finger",
)


def compute_price_trend_from_history(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute historical averages, volatility, and increase/decrease from API records."""
    if not records:
        return {
            "available_days": 0,
            "latest_date": None,
            "latest_modal_price": None,
            "latest_price_per_kg": None,
            "previous_modal_price": None,
            "change_quintal": None,
            "change_per_kg": None,
            "change_percent": None,
            "direction": "unavailable",
            "avg_7d_quintal": None,
            "avg_15d_quintal": None,
            "avg_30d_quintal": None,
            "volatility_std": None,
            "daily_series": [],
            "market_comparison": [],
            "forecast": {
                "available": False,
                "is_estimate": True,
                "points": [],
                "reason": "No historical Mandi API records available.",
                "disclaimer": "Estimates are linear statistical projections and not guaranteed market prices.",
            },
        }

    df = pd.DataFrame(records)
    df["reporting_date"] = pd.to_datetime(df["reporting_date"])
    df = df.sort_values("reporting_date")

    daily = (
        df.groupby(df["reporting_date"].dt.strftime("%Y-%m-%d"))
        .agg(
            avg_modal=("modal_price", "mean"),
            min_price=("min_price", "mean"),
            max_price=("max_price", "mean"),
            markets_count=("market", "nunique"),
        )
        .reset_index()
        .rename(columns={"reporting_date": "date"})
        .sort_values("date")
    )

    daily_series: list[dict[str, Any]] = []
    for _, row in daily.iterrows():
        modal_v = round(float(row["avg_modal"]), 2)
        min_v = round(float(row["min_price"]) if pd.notna(row["min_price"]) else modal_v, 2)
        max_v = round(float(row["max_price"]) if pd.notna(row["max_price"]) else modal_v, 2)
        daily_series.append(
            {
                "date": str(row["date"]),
                "modal_price": modal_v,
                "min_price": min_v,
                "max_price": max_v,
                "price_per_kg": round(modal_v / 100.0, 2),
                "markets_reporting": int(row["markets_count"]),
                "is_forecast": False,
            }
        )

    latest_day = daily_series[-1]
    prev_day = daily_series[-2] if len(daily_series) >= 2 else None
    change_q = round(latest_day["modal_price"] - prev_day["modal_price"], 2) if prev_day else None
    change_pct = (
        round((change_q / prev_day["modal_price"]) * 100.0, 2)
        if prev_day and prev_day["modal_price"] > 0 and change_q is not None
        else None
    )
    if change_pct is None:
        direction = "single_day"
    elif change_pct > 1.5:
        direction = "up"
    elif change_pct < -1.5:
        direction = "down"
    else:
        direction = "stable"

    latest_dt = df["reporting_date"].max()
    df_7 = df[df["reporting_date"] >= (latest_dt - pd.Timedelta(days=6))]
    df_15 = df[df["reporting_date"] >= (latest_dt - pd.Timedelta(days=14))]

    # Market comparison based on latest reporting date per market
    latest_per_market = (
        df.sort_values("reporting_date")
        .groupby(["market", "district"], as_index=False)
        .last()
        .sort_values("modal_price", ascending=False)
    )
    market_comparison = [
        {
            "market": str(r["market"]),
            "district": str(r["district"]),
            "modal_price": round(float(r["modal_price"]), 2),
            "min_price": round(float(r["min_price"]) if pd.notna(r["min_price"]) else float(r["modal_price"]), 2),
            "max_price": round(float(r["max_price"]) if pd.notna(r["max_price"]) else float(r["modal_price"]), 2),
            "price_per_kg": round(float(r["modal_price"]) / 100.0, 2),
            "reporting_date": r["reporting_date"].strftime("%Y-%m-%d"),
        }
        for _, r in latest_per_market.iterrows()
    ]

    # Guarded ML Forecast (Scikit-learn LinearRegression) — ONLY when >= 4 distinct real dates exist
    forecast_block: dict[str, Any]
    if len(daily_series) >= 4:
        base_d = datetime.strptime(daily_series[0]["date"], "%Y-%m-%d").date()
        x_vals = np.array(
            [
                [(datetime.strptime(pt["date"], "%Y-%m-%d").date() - base_d).days]
                for pt in daily_series
            ],
            dtype=float,
        )
        y_vals = np.array([pt["modal_price"] for pt in daily_series], dtype=float)
        model = LinearRegression()
        model.fit(x_vals, y_vals)

        last_d = datetime.strptime(latest_day["date"], "%Y-%m-%d").date()
        slope_per_day = float(model.coef_[0])
        forecast_points = []
        for horizon in (1, 3, 5, 7):
            future_d = last_d + timedelta(days=horizon)
            x_future = np.array([[(future_d - base_d).days]], dtype=float)
            pred_q = max(100.0, round(float(model.predict(x_future)[0]), 2))
            forecast_points.append(
                {
                    "date": future_d.isoformat(),
                    "predicted_modal_price": pred_q,
                    "predicted_price_per_kg": round(pred_q / 100.0, 2),
                    "is_forecast": True,
                }
            )
        forecast_block = {
            "available": True,
            "is_estimate": True,
            "model": "scikit-learn LinearRegression",
            "training_dates": len(daily_series),
            "daily_slope_quintal": round(slope_per_day, 2),
            "projected_direction": "rising" if slope_per_day > 15 else ("falling" if slope_per_day < -15 else "steady"),
            "points": forecast_points,
            "reason": None,
            "disclaimer": "Estimated ML trend based strictly on recent Mandi reporting dates; not guaranteed future prices.",
        }
    else:
        forecast_block = {
            "available": False,
            "is_estimate": True,
            "model": "scikit-learn LinearRegression",
            "training_dates": len(daily_series),
            "points": [],
            "reason": f"Only {len(daily_series)} distinct reporting date(s) returned by API; need at least 4 dates for ML price forecasting.",
            "disclaimer": "Forecast suppressed when insufficient historical dates are available from the Mandi API.",
        }

    std_val = float(df["modal_price"].std(ddof=0)) if len(df) > 1 else 0.0
    return {
        "available_days": len(daily_series),
        "latest_date": latest_day["date"],
        "latest_modal_price": latest_day["modal_price"],
        "latest_price_per_kg": latest_day["price_per_kg"],
        "previous_modal_price": prev_day["modal_price"] if prev_day else None,
        "change_quintal": change_q,
        "change_per_kg": round(change_q / 100.0, 2) if change_q is not None else None,
        "change_percent": change_pct,
        "direction": direction,
        "avg_7d_quintal": round(float(df_7["modal_price"].mean()), 2),
        "avg_15d_quintal": round(float(df_15["modal_price"].mean()), 2),
        "avg_30d_quintal": round(float(df["modal_price"].mean()), 2),
        "volatility_std": round(std_val, 2),
        "daily_series": daily_series,
        "market_comparison": market_comparison,
        "forecast": forecast_block,
    }


def analyze_vegetable_prices(
    *,
    commodity: str,
    state: str = "Karnataka",
    district: str | None = None,
    market: str | None = None,
    days: int = 15,
) -> dict[str, Any]:
    """Run historical analytics, market breakdown, and cross-vegetable comparison."""
    hist = fetch_mandi_history(
        commodity=commodity,
        state=state,
        district=district,
        market=market,
        days=days,
    )
    analysis = compute_price_trend_from_history(hist["records"])
    return {
        "status": hist["status"],
        "commodity": commodity,
        "state": state,
        "district": district,
        "market": market,
        "requested_days": days,
        "retrieved_at": hist["retrieved_at"],
        "error": hist.get("error"),
        **analysis,
    }


def get_vegetable_cards_snapshot(
    *,
    state: str = "Karnataka",
    district: str | None = None,
    market: str | None = None,
    target_date: str | None = None,
) -> dict[str, Any]:
    """Build Vegetable Market Intelligence cards strictly from real Mandi API responses."""
    comm_res = fetch_mandi_commodities(state=state)
    if comm_res["status"] == "error":
        return {
            "status": "error",
            "state": state,
            "cards": [],
            "available_commodities": [],
            "error": comm_res["error"],
            "retrieved_at": comm_res["retrieved_at"],
        }

    reported_map = {c["commodity"]: c for c in comm_res["commodities"]}
    # Pick reported vegetables from our core vegetable list first, plus any reported veggies
    selected_vegetables = [veg for veg in KEY_VEGETABLES if veg in reported_map]
    if not selected_vegetables:
        selected_vegetables = [c["commodity"] for c in comm_res["commodities"][:12]]

    today_str = target_date or date_cls.today().isoformat()
    yesterday_str = (datetime.strptime(today_str, "%Y-%m-%d").date() - timedelta(days=1)).isoformat()

    def _load_card(veg: str) -> dict[str, Any] | None:
        current = fetch_mandi_prices(
            commodity=veg,
            state=state,
            district=district,
            market=market,
            date=target_date,
            limit=50,
        )
        if current["status"] != "ok" or not current["records"]:
            return None

        recs = current["records"]
        modal_vals = [r["modal_price"] for r in recs]
        avg_modal = round(float(np.mean(modal_vals)), 2)
        min_v = round(float(min(r["min_price"] or r["modal_price"] for r in recs)), 2)
        max_v = round(float(max(r["max_price"] or r["modal_price"] for r in recs)), 2)
        rep = recs[0]

        # Real trend check against previous date (never fabricated)
        prev_res = fetch_mandi_prices(
            commodity=veg,
            state=state,
            district=district,
            market=market,
            date=yesterday_str,
            limit=50,
        )
        change_pct = None
        trend_dir = "flat"
        if prev_res["status"] == "ok" and prev_res["records"]:
            prev_avg = float(np.mean([r["modal_price"] for r in prev_res["records"]]))
            if prev_avg > 0:
                change_pct = round(((avg_modal - prev_avg) / prev_avg) * 100.0, 2)
                trend_dir = "up" if change_pct > 1.0 else ("down" if change_pct < -1.0 else "flat")

        return {
            "vegetable": veg,
            "state": rep["state"],
            "district": rep["district"] if district or len(current["districts"]) == 1 else f"{len(current['districts'])} Districts",
            "market": rep["market"] if market or len(recs) == 1 else f"{rep['market']} (+{len(recs) - 1})",
            "variety": rep["variety"],
            "min_price": min_v,
            "max_price": max_v,
            "modal_price": avg_modal,
            "price_per_quintal": avg_modal,
            "price_per_kg": round(avg_modal / 100.0, 2),
            "reporting_date": rep["reporting_date"],
            "retrieved_at": current["retrieved_at"],
            "markets_count": len(recs),
            "change_percent": change_pct,
            "trend": trend_dir,
            "records": recs,
        }

    cards: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for card in pool.map(_load_card, selected_vegetables):
            if card is not None:
                cards.append(card)

    def _compact_card(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "vegetable": item["vegetable"],
            "price_per_kg": item["price_per_kg"],
            "modal_price": item["modal_price"],
            "market": item["market"],
            "district": item["district"],
            "reporting_date": item["reporting_date"],
            "change_percent": item.get("change_percent"),
            "trend": item.get("trend", "flat"),
        }

    highest = _compact_card(max(cards, key=lambda c: float(c["price_per_kg"]))) if cards else None
    lowest = _compact_card(min(cards, key=lambda c: float(c["price_per_kg"]))) if cards else None
    increasing = [
        _compact_card(c)
        for c in sorted(
            [x for x in cards if (x.get("change_percent") or 0.0) > 0.0],
            key=lambda x: float(x.get("change_percent") or 0.0),
            reverse=True,
        )
    ][:4]
    decreasing = [
        _compact_card(c)
        for c in sorted(
            [x for x in cards if (x.get("change_percent") or 0.0) < 0.0],
            key=lambda x: float(x.get("change_percent") or 0.0),
        )
    ][:4]

    return {
        "status": "ok" if cards else "empty",
        "state": state,
        "count": len(cards),
        "cards": cards,
        "highlights": {
            "highest_priced": highest,
            "lowest_priced": lowest,
            "increasing": increasing,
            "decreasing": decreasing,
        },
        "available_commodities": comm_res["commodities"],
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "error": None if cards else "No vegetable price records matched the selected filters.",
    }
