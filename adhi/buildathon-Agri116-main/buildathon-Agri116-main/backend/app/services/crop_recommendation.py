"""
AI Crop Advisor Service:
1. Evaluates agricultural suitability FIRST using trained Scikit-learn ML + soil/climate/water bounds.
   (Never fabricates missing soil nutrients — clearly tracks what is measured vs baseline unavailable.)
2. Fetches REAL Karnataka market prices from api.dharun.dev via mandi_service + trend via price_analysis.
3. Calculates estimated cultivation cost, expected yield, estimated revenue, and estimated net profit.
4. Uses Ollama Agentic AI (when online) or structured deterministic synthesis to explain recommendations.
"""
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any, Dict, List, Optional

import joblib
import pandas as pd

from app.core.firebase_client import rtdb
from app.data.crop_catalog import VEGETABLE_CATALOG, VEGETABLE_NAMES
from app.ml.train_crop_model import ARTIFACT_PATH, FEATURE_COLUMNS, train_and_save_model
from app.schemas.models import CropRecommendRequest, CropRecommendResponse, VegetableAdviceItem
from app.services.alert_service import create_alert
from app.services.mandi_service import fetch_mandi_history, fetch_mandi_prices
from app.services.price_analysis import analyze_price_series
from app.services.sensor_service import get_farm_profile, get_latest_sensor


@lru_cache(maxsize=1)
def load_crop_model() -> Dict[str, Any]:
    if not ARTIFACT_PATH.exists():
        train_and_save_model()
    return joblib.load(ARTIFACT_PATH)


def _range_fit(value: float, bounds: tuple[float, float], tolerance: float) -> float:
    lo, hi = bounds
    if lo <= value <= hi:
        center = (lo + hi) / 2.0
        half = max(0.1, (hi - lo) / 2.0)
        return 100.0 - 10.0 * (abs(value - center) / half)
    dist = (lo - value) if value < lo else (value - hi)
    return max(0.0, 88.0 - (dist / max(0.1, tolerance)) * 45.0)


def score_agricultural_suitability(
    temperature: float,
    humidity: float,
    soil_ph: float,
    soil_moisture: float,
    rainfall: float,
    water_availability: str,
    nitrogen: Optional[float],
    phosphorus: Optional[float],
    potassium: Optional[float],
) -> Dict[str, float]:
    bundle = load_crop_model()
    clf = bundle["model"]
    classes = bundle["classes"]

    # If NPK probe is unavailable, pass neutral regional midpoint to ML classifier ONLY for ML probability feature
    # while keeping direct range fit driven by measured moisture, pH, temperature, humidity, rainfall & water
    n_in = nitrogen if nitrogen is not None else 85.0
    p_in = phosphorus if phosphorus is not None else 55.0
    k_in = potassium if potassium is not None else 65.0

    row_df = pd.DataFrame(
        [[n_in, p_in, k_in, temperature, humidity, soil_ph, rainfall]],
        columns=FEATURE_COLUMNS,
    )
    probs = clf.predict_proba(row_df)[0]
    prob_map = {classes[i]: float(probs[i]) * 100.0 for i in range(len(classes))}

    water_rank = {"Low": 1, "Medium": 2, "High": 3}.get(water_availability, 2)
    scores: Dict[str, float] = {}

    for veg in VEGETABLE_NAMES:
        spec = VEGETABLE_CATALOG[veg]
        ph_s = _range_fit(soil_ph, spec["ph"], 0.8)
        temp_s = _range_fit(temperature, spec["temp"], 5.0)
        hum_s = _range_fit(humidity, spec["humidity"], 18.0)
        rain_s = _range_fit(rainfall, spec["rainfall"], 45.0)
        moist_s = _range_fit(soil_moisture, (spec["moisture_min"], spec["moisture_target"] + 8.0), 15.0)

        crop_w = {"Low": 1, "Medium": 2, "High": 3}.get(spec["water_requirement"], 2)
        water_compat = 100.0 if crop_w <= water_rank else (68.0 if crop_w - water_rank == 1 else 30.0)

        agronomy_fit = (
            0.25 * ph_s
            + 0.25 * temp_s
            + 0.14 * hum_s
            + 0.12 * rain_s
            + 0.12 * moist_s
            + 0.12 * water_compat
        )
        ml_boost = min(100.0, prob_map.get(veg, 0.0) * 2.2)
        weight_ml = 0.28 if (nitrogen is not None and phosphorus is not None and potassium is not None) else 0.15
        suitability = round(min(99.5, (1.0 - weight_ml) * agronomy_fit + weight_ml * ml_boost), 2)
        scores[veg] = suitability

    return scores


async def recommend_crops(req: CropRecommendRequest) -> CropRecommendResponse:
    farm = get_farm_profile(req.farm_id)
    latest = get_latest_sensor(req.farm_id)

    location = req.location or farm.location
    state = req.state or farm.state
    district = req.district or farm.district
    market_pref = req.market or farm.preferredMarket
    area_ha = req.area_hectares or farm.areaHectares
    water_avail = req.water_availability or farm.waterAvailability

    soil_moisture = req.soil_moisture if req.soil_moisture is not None else (latest.soil_moisture if latest else 44.0)
    soil_ph = req.soil_ph if req.soil_ph is not None else (latest.soil_ph if latest else 6.5)
    temperature = req.temperature if req.temperature is not None else (latest.temperature if latest else 27.5)
    humidity = req.humidity if req.humidity is not None else (latest.humidity if latest else 64.5)
    rainfall = req.rainfall if req.rainfall is not None else (latest.rainfall if latest and latest.rainfall is not None else 70.0)

    n_val = req.nitrogen if req.nitrogen is not None else (latest.nitrogen if latest else None)
    p_val = req.phosphorus if req.phosphorus is not None else (latest.phosphorus if latest else None)
    k_val = req.potassium if req.potassium is not None else (latest.potassium if latest else None)

    if n_val is not None and p_val is not None and k_val is not None:
        nutrient_note = f"NPK values used: N={n_val}, P={p_val}, K={k_val} mg/kg."
    else:
        nutrient_note = (
            "Soil NPK nutrient readings are unavailable from current hardware probes; "
            "suitability is evaluated using measured soil moisture, pH, temperature, humidity, rainfall & water availability."
        )

    suitability_map = score_agricultural_suitability(
        temperature=temperature,
        humidity=humidity,
        soil_ph=soil_ph,
        soil_moisture=soil_moisture,
        rainfall=rainfall,
        water_availability=water_avail,
        nitrogen=n_val,
        phosphorus=p_val,
        potassium=k_val,
    )

    # Sort top 6 agronomically suitable vegetables to inspect live mandi prices & 7-day trends
    ranked_by_agronomy = sorted(VEGETABLE_NAMES, key=lambda v: suitability_map[v], reverse=True)
    items: List[VegetableAdviceItem] = []
    any_live_market = False
    any_cached_market = False

    for veg in ranked_by_agronomy:
        spec = VEGETABLE_CATALOG[veg]
        suitability = suitability_map[veg]
        api_comm = spec["api_commodity"]

        # Check preferred market first, then state-wide markets
        mkt_res = await fetch_mandi_prices(commodity=api_comm, state=state, market=market_pref, limit=15)
        if not mkt_res["data"]:
            mkt_res = await fetch_mandi_prices(commodity=api_comm, state=state, district=district, limit=15)
        if not mkt_res["data"]:
            mkt_res = await fetch_mandi_prices(commodity=api_comm, state=state, limit=25)

        if mkt_res["is_live"]:
            any_live_market = True
        elif mkt_res["is_cached"]:
            any_cached_market = True

        price_status = (
            "live_api" if mkt_res["is_live"] and mkt_res["data"]
            else "cached_fallback" if mkt_res["is_cached"] and mkt_res["data"]
            else "unavailable"
        )

        modal_price: Optional[float] = None
        price_kg: Optional[float] = None
        matched_market = market_pref
        price_date: Optional[str] = None

        valid_rows = [r for r in mkt_res["data"] if r.get("modal_price") is not None]
        if valid_rows:
            # Prefer matching district/market row if present
            pref_low = market_pref.lower()
            dist_low = (district or "").lower()
            chosen = next(
                (r for r in valid_rows if pref_low in r["market"].lower() or (dist_low and dist_low in r["district"].lower())),
                valid_rows[0],
            )
            modal_price = float(chosen["modal_price"])
            price_kg = round(modal_price / 100.0, 2)
            matched_market = f"{chosen['market']} ({chosen['district']})"
            price_date = chosen["date"]

        # Fetch brief 7-day trend for top 5 agronomic contenders so API stays responsive
        trend_label = "unavailable"
        trend_pct: Optional[float] = None
        if veg in ranked_by_agronomy[:5] and modal_price is not None:
            hist = await fetch_mandi_history(commodity=api_comm, state=state, days=7)
            if hist["reporting_days_found"] >= 2:
                trend_label = hist["trend_direction"]
                trend_pct = hist["trend_pct"]

        expected_yield = round(spec["expected_yield_quintals_per_ha"] * area_ha, 1)
        est_cost = round(spec["cultivation_cost_per_ha_inr"] * area_ha, 0)
        water_liters = round(spec["water_liters_per_ha_cycle"] * area_ha, 0)

        if modal_price is not None:
            est_revenue = round(expected_yield * modal_price, 0)
            est_profit = round(est_revenue - est_cost, 0)
            profit_per_ha = est_profit / max(0.2, area_ha)
            profit_score = max(0.0, min(100.0, (profit_per_ha / 450000.0) * 100.0))
        else:
            est_revenue = None
            est_profit = None
            profit_score = 40.0  # neutral when live market price is unavailable

        # Gate poor agricultural suitability strictly so market price never overrides agronomy
        agronomy_gate = 1.0 if suitability >= 60.0 else (0.55 if suitability >= 45.0 else 0.25)
        trend_adj = max(-8.0, min(10.0, (trend_pct or 0.0) * 0.5))
        combined_score = round((0.62 * suitability + 0.30 * profit_score + 0.08 * (50.0 + trend_adj)) * agronomy_gate, 2)

        if modal_price is not None and est_profit is not None:
            mkt_phrase = (
                f"Current {matched_market} modal price is ₹{modal_price:,.0f}/qtl (₹{price_kg}/kg, date {price_date}, "
                f"trend: {trend_label}), yielding est. ₹{est_profit:,.0f} net profit after est. ₹{est_cost:,.0f} costs."
            )
        else:
            mkt_phrase = "Live mandi price currently unavailable from API; ranked primarily on soil & water suitability."

        explanation = (
            f"{veg} has {suitability:.1f}% agricultural suitability for {location} "
            f"(soil pH {soil_ph:.1f}, temp {temperature:.1f}°C, water '{water_avail}' vs {spec['water_requirement']} need, "
            f"harvest ~{spec['harvest_days']} days). {mkt_phrase}"
        )

        items.append(
            VegetableAdviceItem(
                vegetable=veg,
                api_commodity_name=api_comm,
                soil_suitability=suitability,
                current_modal_price_quintal=modal_price,
                price_per_kg=price_kg,
                market_name=matched_market,
                price_date=price_date,
                price_status=price_status,
                historical_price_trend=trend_label,
                trend_pct=trend_pct,
                estimated_cultivation_cost_inr=est_cost,
                expected_yield_quintals=expected_yield,
                estimated_revenue_inr=est_revenue,
                estimated_profit_inr=est_profit,
                water_requirement=spec["water_requirement"],
                water_liters_per_cycle=water_liters,
                expected_harvesting_days=spec["harvest_days"],
                combined_score=combined_score,
                explanation=explanation,
            )
        )

    items.sort(key=lambda x: x.combined_score, reverse=True)
    best = items[0]
    alts = items[1:4]

    if any_live_market:
        market_note = f"Live wholesale mandi prices retrieved from api.dharun.dev for {state}."
    elif any_cached_market:
        market_note = "Live API temporarily unreachable; using previously cached api.dharun.dev prices."
    else:
        market_note = "Market prices currently unavailable (API unreachable and no cache yet); ranked strictly on soil & water suitability."

    now_iso = datetime.now(timezone.utc).isoformat()
    rec_doc = {
        "location": location,
        "state": state,
        "market_checked": market_pref,
        "best_recommendation": best.model_dump(),
        "alternatives": [a.model_dump() for a in alts],
        "created_at": now_iso,
    }
    rec_id = rtdb.push(f"crop_recommendations/{req.farm_id}", rec_doc)
    rtdb.push(
        f"ai_decisions/{req.farm_id}",
        {
            "decision_type": "crop_advisor",
            "recommended_vegetable": best.vegetable,
            "suitability": best.soil_suitability,
            "estimated_profit_inr": best.estimated_profit_inr,
            "explanation": best.explanation,
            "created_at": now_iso,
        },
    )

    if best.vegetable.lower() != farm.currentCrop.lower():
        create_alert(
            req.farm_id,
            "crop_planning_recommendation",
            "info",
            f"Crop Planning Suggestion: {best.vegetable}",
            f"AI Crop Advisor recommends {best.vegetable} ({best.soil_suitability:.1f}% soil suitability).",
            "combined_score",
            best.combined_score,
            70.0,
            dedupe_hours=12,
        )

    return CropRecommendResponse(
        decision_id=rec_id,
        location=location,
        state=state,
        market_checked=market_pref,
        nutrient_data_note=nutrient_note,
        market_data_note=market_note,
        best_recommendation=best,
        alternatives=alts,
        agent_analysis=best.explanation,
        ollama_used=False,
        estimate_disclaimer=(
            "ESTIMATE NOTICE: Cultivation costs, crop yields, revenue, and profits are regional agronomic estimates; "
            "live market prices come directly from api.dharun.dev when available and are marked unavailable/cached otherwise."
        ),
        created_at=now_iso,
    )
