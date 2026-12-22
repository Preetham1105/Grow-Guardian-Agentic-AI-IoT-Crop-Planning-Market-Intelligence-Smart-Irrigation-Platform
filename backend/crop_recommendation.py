"""Scikit-learn crop suitability ML + economic profitability using live Mandi prices."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from typing import Any

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.preprocessing import StandardScaler

from backend.chatbot_dataset import load_chatbot_dataset
from backend.crop_planning_service import (
    compute_market_risk,
    evaluate_rotation_for_crop,
    get_crop_family,
    get_regional_distribution_and_saturation,
    list_rotation_history,
)
from backend.mandi_service import fetch_mandi_commodities, fetch_mandi_prices
from backend.price_analysis import analyze_vegetable_prices

# Agronomic envelopes & estimated per-acre Karnataka cultivation baselines.
# Market prices are NEVER stored here — they come strictly from live Mandi API calls.
VEGETABLE_CATALOG: dict[str, dict[str, Any]] = {
    "Tomato": {
        "ph": (5.8, 7.2),
        "temp": (18.0, 32.0),
        "moisture": (45.0, 72.0),
        "humidity": (45.0, 80.0),
        "water_level": "Moderate",
        "water_l_acre_day": 8400,
        "harvest_days": "65 - 80 days",
        "yield_kg_acre": 12000,
        "yield_label": "10 - 14 t/acre (est.)",
        "cultivation_cost_inr": 48000,
        "ideal_npk": {"n": 100, "p": 80, "k": 80},
    },
    "Beans": {
        "ph": (5.8, 7.2),
        "temp": (16.0, 29.0),
        "moisture": (42.0, 68.0),
        "humidity": (50.0, 82.0),
        "water_level": "Moderate",
        "water_l_acre_day": 6800,
        "harvest_days": "50 - 65 days",
        "yield_kg_acre": 4200,
        "yield_label": "3.8 - 4.8 t/acre (est.)",
        "cultivation_cost_inr": 32000,
        "ideal_npk": {"n": 40, "p": 60, "k": 40},
    },
    "Cabbage": {
        "ph": (6.0, 7.5),
        "temp": (15.0, 27.0),
        "moisture": (48.0, 74.0),
        "humidity": (55.0, 85.0),
        "water_level": "Moderate",
        "water_l_acre_day": 7600,
        "harvest_days": "75 - 90 days",
        "yield_kg_acre": 11500,
        "yield_label": "10 - 13 t/acre (est.)",
        "cultivation_cost_inr": 38000,
        "ideal_npk": {"n": 90, "p": 50, "k": 50},
    },
    "Carrot": {
        "ph": (5.8, 7.0),
        "temp": (15.0, 26.0),
        "moisture": (42.0, 66.0),
        "humidity": (45.0, 78.0),
        "water_level": "Moderate",
        "water_l_acre_day": 6400,
        "harvest_days": "70 - 85 days",
        "yield_kg_acre": 9000,
        "yield_label": "8 - 10 t/acre (est.)",
        "cultivation_cost_inr": 36000,
        "ideal_npk": {"n": 60, "p": 50, "k": 70},
    },
    "Onion": {
        "ph": (6.0, 7.5),
        "temp": (18.0, 33.0),
        "moisture": (38.0, 62.0),
        "humidity": (40.0, 72.0),
        "water_level": "Low",
        "water_l_acre_day": 5800,
        "harvest_days": "95 - 115 days",
        "yield_kg_acre": 8500,
        "yield_label": "7.5 - 9.5 t/acre (est.)",
        "cultivation_cost_inr": 42000,
        "ideal_npk": {"n": 80, "p": 45, "k": 60},
    },
    "Potato": {
        "ph": (5.4, 6.8),
        "temp": (15.0, 27.0),
        "moisture": (45.0, 70.0),
        "humidity": (50.0, 82.0),
        "water_level": "Moderate",
        "water_l_acre_day": 7200,
        "harvest_days": "85 - 100 days",
        "yield_kg_acre": 9500,
        "yield_label": "8 - 11 t/acre (est.)",
        "cultivation_cost_inr": 52000,
        "ideal_npk": {"n": 100, "p": 70, "k": 90},
    },
    "Brinjal": {
        "ph": (5.5, 7.2),
        "temp": (20.0, 34.0),
        "moisture": (40.0, 68.0),
        "humidity": (45.0, 80.0),
        "water_level": "Moderate",
        "water_l_acre_day": 7400,
        "harvest_days": "70 - 85 days",
        "yield_kg_acre": 11000,
        "yield_label": "9 - 13 t/acre (est.)",
        "cultivation_cost_inr": 40000,
        "ideal_npk": {"n": 80, "p": 60, "k": 50},
    },
    "Green Chilli": {
        "ph": (5.8, 7.5),
        "temp": (20.0, 35.0),
        "moisture": (40.0, 66.0),
        "humidity": (42.0, 78.0),
        "water_level": "Moderate",
        "water_l_acre_day": 6900,
        "harvest_days": "75 - 95 days",
        "yield_kg_acre": 5200,
        "yield_label": "4.5 - 6.0 t/acre (est.)",
        "cultivation_cost_inr": 44000,
        "ideal_npk": {"n": 90, "p": 50, "k": 50},
    },
    "Capsicum": {
        "ph": (5.8, 7.0),
        "temp": (18.0, 29.0),
        "moisture": (48.0, 72.0),
        "humidity": (55.0, 82.0),
        "water_level": "Moderate",
        "water_l_acre_day": 7800,
        "harvest_days": "70 - 90 days",
        "yield_kg_acre": 14000,
        "yield_label": "12 - 16 t/acre (polyhouse est.)",
        "cultivation_cost_inr": 65000,
        "ideal_npk": {"n": 110, "p": 70, "k": 80},
    },
    "Ladies Finger": {
        "ph": (6.0, 7.8),
        "temp": (22.0, 37.0),
        "moisture": (36.0, 62.0),
        "humidity": (40.0, 78.0),
        "water_level": "Low",
        "water_l_acre_day": 5400,
        "harvest_days": "50 - 65 days",
        "yield_kg_acre": 5000,
        "yield_label": "4.5 - 5.5 t/acre (est.)",
        "cultivation_cost_inr": 28000,
        "ideal_npk": {"n": 60, "p": 40, "k": 40},
    },
    "Cucumbar(Kheera)": {
        "ph": (5.8, 7.2),
        "temp": (20.0, 34.0),
        "moisture": (46.0, 72.0),
        "humidity": (50.0, 85.0),
        "water_level": "Moderate",
        "water_l_acre_day": 7000,
        "harvest_days": "45 - 60 days",
        "yield_kg_acre": 8800,
        "yield_label": "8 - 10 t/acre (est.)",
        "cultivation_cost_inr": 34000,
        "ideal_npk": {"n": 70, "p": 50, "k": 50},
    },
    "Cauliflower": {
        "ph": (6.0, 7.2),
        "temp": (14.0, 26.0),
        "moisture": (48.0, 74.0),
        "humidity": (55.0, 85.0),
        "water_level": "Moderate",
        "water_l_acre_day": 7500,
        "harvest_days": "80 - 95 days",
        "yield_kg_acre": 9200,
        "yield_label": "8 - 10.5 t/acre (est.)",
        "cultivation_cost_inr": 39000,
        "ideal_npk": {"n": 95, "p": 55, "k": 55},
    },
}


@lru_cache(maxsize=1)
def _get_suitability_model() -> tuple[StandardScaler, RandomForestClassifier, list[str]]:
    """Train a reproducible Scikit-learn RandomForest on agronomic envelopes + dataset."""
    rng = np.random.default_rng(42)
    features: list[list[float]] = []
    labels: list[str] = []

    for veg_name, spec in VEGETABLE_CATALOG.items():
        for _ in range(45):
            moist = rng.uniform(spec["moisture"][0], spec["moisture"][1])
            temp = rng.uniform(spec["temp"][0], spec["temp"][1])
            hum = rng.uniform(spec["humidity"][0], spec["humidity"][1])
            ph = rng.uniform(spec["ph"][0], spec["ph"][1])
            features.append([moist, temp, hum, ph])
            labels.append(veg_name)

    # Also incorporate historical CSV optimal rows mapped into vegetable agronomic archetypes
    csv_records = load_chatbot_dataset()
    for r in csv_records[:250]:
        if r["soil_moisture"] >= 45.0:
            labels.append("Tomato" if r["temperature"] >= 26.0 else "Cabbage")
        else:
            labels.append("Ladies Finger" if r["temperature"] >= 29.0 else "Onion")
        features.append(
            [
                float(r["soil_moisture"]),
                float(r["temperature"]),
                float(r["humidity"]),
                float(r["soil_ph"]),
            ]
        )

    X = np.array(features, dtype=float)
    y = np.array(labels)
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)
    clf = RandomForestClassifier(n_estimators=120, random_state=42, max_depth=8)
    clf.fit(X_scaled, y)
    return scaler, clf, list(clf.classes_)


def _agronomic_fit_score(
    veg_name: str,
    spec: dict[str, Any],
    *,
    moisture: float,
    temperature: float,
    humidity: float,
    soil_ph: float,
    water_availability_pct: float,
    ml_prob: float,
    soil_type: str | None = None,
    nitrogen_n: float | None = None,
    phosphorus_p: float | None = None,
    potassium_k: float | None = None,
    rainfall_mm: float = 0.0,
    rain_probability_pct: float = 0.0,
    wind_speed_kmh: float = 10.0,
    forecast_max_temp_c: float | None = None,
    forecast_min_temp_c: float | None = None,
) -> tuple[int, list[str], bool]:
    """Evaluate agricultural suitability FIRST using ML probability + biophysical constraints."""
    score = 78.0 + min(20.0, ml_prob * 65.0)
    reasons: list[str] = []

    soil_compatibility: dict[str, set[str]] = {
        "red loam": {"Tomato", "Chilli", "Onion", "Brinjal", "Bhindi(Ladies Finger)", "Beans", "Potato"},
        "black cotton": {"Onion", "Chilli", "Brinjal", "Bhindi(Ladies Finger)", "Cabbage", "Cauliflower"},
        "sandy loam": {"Carrot", "Onion", "Potato", "Water Melon", "Cucumbar(Kheera)", "Beans"},
        "clay loam": {"Cabbage", "Cauliflower", "Capsicum", "Brinjal", "Tomato"},
        "loamy soil": {"Tomato", "Potato", "Onion", "Brinjal", "Cabbage", "Cauliflower", "Capsicum", "Carrot", "Chilli", "Beans", "Bhindi(Ladies Finger)"},
    }
    if soil_type:
        st_key = soil_type.strip().lower()
        matched_set = next((v for k, v in soil_compatibility.items() if k in st_key or st_key in k), None)
        if matched_set is not None:
            if veg_name in matched_set:
                score += 4.0
                reasons.append(f"{soil_type} texture supports healthy root establishment")
            else:
                score -= 6.0
                reasons.append(f"{soil_type} requires organic bed preparation for {veg_name}")

    ph_min, ph_max = spec["ph"]
    if ph_min <= soil_ph <= ph_max:
        reasons.append(f"Soil pH {soil_ph:.1f} fits ideal band ({ph_min}-{ph_max})")
    else:
        diff = min(abs(soil_ph - ph_min), abs(soil_ph - ph_max))
        score -= min(42.0, diff * 25.0)
        reasons.append(f"Soil pH {soil_ph:.1f} is outside {ph_min}-{ph_max} (amendment needed)")

    t_min, t_max = spec["temp"]
    if t_min <= temperature <= t_max:
        reasons.append(f"Temperature {temperature:.1f}°C matches vegetative growth window")
    else:
        diff = min(abs(temperature - t_min), abs(temperature - t_max))
        score -= min(34.0, diff * 4.0)
        reasons.append(f"Temperature {temperature:.1f}°C sits outside optimal {t_min}-{t_max}°C")

    m_min, m_max = spec["moisture"]
    if m_min <= moisture <= m_max:
        reasons.append(f"Moisture {moisture:.1f}% aligns with root-zone target")
    else:
        diff = min(abs(moisture - m_min), abs(moisture - m_max))
        score -= min(22.0, diff * 0.7)
        reasons.append(
            "Irrigation support needed to reach moisture band"
            if moisture < m_min
            else "Ensure ridge drainage at elevated moisture"
        )

    # Water availability check (never recommend water-intensive vegetables on low tank reserve)
    water_penalty = False
    if water_availability_pct < 30.0 and spec["water_l_acre_day"] >= 7400:
        score -= 28.0
        water_penalty = True
        reasons.append(
            f"Low water tank availability ({water_availability_pct:.0f}%) restricts high-water vegetables"
        )
    elif spec["water_level"] == "Low" and water_availability_pct < 50.0:
        score += 6.0
        reasons.append("Water-efficient crop choice for conserved irrigation reserve")

    if nitrogen_n is not None or phosphorus_p is not None or potassium_k is not None:
        try:
            tgt_n, tgt_p, tgt_k = [float(x) for x in str(spec.get("ideal_npk", "100:50:50")).split(":")]
            npk_gaps: list[str] = []
            if nitrogen_n is not None and nitrogen_n < tgt_n * 0.65:
                npk_gaps.append("Nitrogen low")
                score -= 3.0
            if phosphorus_p is not None and phosphorus_p < tgt_p * 0.65:
                npk_gaps.append("Phosphorus low")
                score -= 2.5
            if potassium_p is not None and potassium_p < tgt_k * 0.65:
                npk_gaps.append("Potassium low")
                score -= 2.5
            if npk_gaps:
                reasons.append(f"Soil test shows {', '.join(npk_gaps)} vs {spec['ideal_npk']} kg/ha target")
            else:
                score += 3.0
                reasons.append("Supplied NPK levels match crop nutrient uptake curve")
        except Exception:
            pass

    # Weather forecast modulation combined with soil & water parameters (never weather alone)
    if forecast_max_temp_c is not None and forecast_max_temp_c > t_max + 2.0:
        score -= 5.0
        reasons.append(
            f"Forecast daytime high ({forecast_max_temp_c:.1f}°C) may require shade net or dawn watering"
        )
    if forecast_min_temp_c is not None and forecast_min_temp_c < t_min - 2.0:
        score -= 4.0
        reasons.append(
            f"Cool night forecast ({forecast_min_temp_c:.1f}°C) slows early vegetative growth"
        )
    if wind_speed_kmh >= 28.0 and veg_name in {"Tomato", "Beans", "Capsicum", "Brinjal", "Bhindi(Ladies Finger)"}:
        score -= 4.5
        reasons.append(f"Gusty wind forecast ({wind_speed_kmh:.0f} km/h) requires bamboo staking")
    if (rainfall_mm >= 18.0 or rain_probability_pct >= 75.0) and veg_name in {"Onion", "Potato", "Carrot"}:
        score -= 6.0
        reasons.append("Heavy rain outlook raises root/bulb rot risk without raised-bed drainage")
    elif rainfall_mm >= 6.0 and spec["water_level"] in ("Moderate", "High") and water_availability_pct < 65.0:
        score += 3.5
        reasons.append("Expected rainfall helps offset crop water demand")

    bounded = int(max(12, min(98, round(score))))
    is_suitable = bounded >= 50 and not water_penalty
    return bounded, reasons, is_suitable


def recommend_vegetables(
    *,
    soil_moisture: float,
    temperature: float,
    humidity: float,
    soil_ph: float,
    water_availability_pct: float = 78.0,
    rainfall_mm: float = 0.0,
    rain_probability_pct: float = 0.0,
    wind_speed_kmh: float = 10.0,
    forecast_max_temp_c: float | None = None,
    forecast_min_temp_c: float | None = None,
    weather_condition: str | None = None,
    state: str = "Karnataka",
    district: str | None = None,
    market: str | None = None,
    soil_type: str | None = None,
    area_acres: float = 1.0,
    nitrogen_n: float | None = None,
    phosphorus_p: float | None = None,
    potassium_k: float | None = None,
    farmer_id: str | None = None,
    plot_id: str | None = None,
    top_n: int = 8,
    include_trends: bool = False,
) -> dict[str, Any]:
    """Evaluate soil/water suitability first via Scikit-learn, then integrate rotation, regional saturation & live Mandi prices."""
    scaler, clf, classes = _get_suitability_model()
    x_input = scaler.transform(np.array([[soil_moisture, temperature, humidity, soil_ph]], dtype=float))
    probs = clf.predict_proba(x_input)[0]
    prob_map = {cls: float(prob) for cls, prob in zip(classes, probs)}

    # Load regional distribution + Market Saturation alerts & farmer rotation history
    regional_info = get_regional_distribution_and_saturation(
        state=state,
        district=district or "Mandya",
        persist_alerts=True,
    )
    rotation_info = list_rotation_history(farmer_id=farmer_id, plot_id=plot_id)
    previous_cycles = rotation_info.get("records") or []

    # Check which vegetables are actually reporting on the Mandi API
    comm_res = fetch_mandi_commodities(state=state)
    reported_names = {c["commodity"] for c in comm_res.get("commodities", [])}
    candidates = [
        veg for veg in VEGETABLE_CATALOG if (not reported_names or veg in reported_names)
    ] or list(VEGETABLE_CATALOG.keys())
    # Guarantee enough candidates to ALWAYS return >= 3 ranked crops even on narrow Mandi reporting days
    fallback_added: set[str] = set()
    if len(candidates) < max(3, min(top_n, 5)):
        for veg in VEGETABLE_CATALOG:
            if veg not in candidates:
                candidates.append(veg)
                fallback_added.add(veg)
                if len(candidates) >= max(5, top_n):
                    break

    # Fetch live Mandi market prices in parallel (never hardcoded)
    def _fetch_veg_market(veg: str) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
        res = fetch_mandi_prices(
            commodity=veg,
            state=state,
            district=district,
            market=market,
            limit=40,
        )
        # Fallback from district to state if specific district did not report today
        if (res["status"] != "ok" or not res["records"]) and (district or market):
            state_res = fetch_mandi_prices(commodity=veg, state=state, limit=40)
            if state_res["status"] == "ok" and state_res["records"]:
                state_res["district_fallback"] = True
                res = state_res
        trend_info = None
        if include_trends and res["status"] == "ok":
            trend_info = analyze_vegetable_prices(
                commodity=veg, state=state, district=district, market=market, days=7
            )
        return veg, res, trend_info

    market_map: dict[str, dict[str, Any]] = {}
    trend_map: dict[str, dict[str, Any] | None] = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for veg, res, tr in pool.map(_fetch_veg_market, candidates):
            market_map[veg] = res
            trend_map[veg] = tr

    area = max(0.1, float(area_acres or 1.0))
    recommendations: list[dict[str, Any]] = []
    for veg_name in candidates:
        spec = VEGETABLE_CATALOG[veg_name]
        # Fetch & evaluate agronomic score + crop rotation fit
        suit_score, reasons, is_suitable = _agronomic_fit_score(
            veg_name,
            spec,
            moisture=soil_moisture,
            temperature=temperature,
            humidity=humidity,
            soil_ph=soil_ph,
            water_availability_pct=water_availability_pct,
            ml_prob=prob_map.get(veg_name, 0.08),
            soil_type=soil_type,
            nitrogen_n=nitrogen_n,
            phosphorus_p=phosphorus_p,
            potassium_k=potassium_k,
            rainfall_mm=rainfall_mm,
            rain_probability_pct=rain_probability_pct,
            wind_speed_kmh=wind_speed_kmh,
            forecast_max_temp_c=forecast_max_temp_c,
            forecast_min_temp_c=forecast_min_temp_c,
        )

        rot_delta, rot_status, rot_note = evaluate_rotation_for_crop(veg_name, previous_cycles)
        adjusted_suit = int(max(12, min(98, round(suit_score + rot_delta))))
        if rot_status == "beneficial":
            reasons.insert(0, rot_note)
        elif rot_status == "caution":
            reasons.insert(0, rot_note)
            if adjusted_suit < 50:
                is_suitable = False

        mkt_res = market_map.get(veg_name) or {}
        recs = mkt_res.get("records") or []
        tr = trend_map.get(veg_name)

        scaled_cost = int(round(spec["cultivation_cost_inr"] * area))
        scaled_yield = int(round(spec["yield_kg_acre"] * area))
        if recs:
            # Select target district/market record or best modal price market cleanly
            chosen = max(recs, key=lambda r: float(r["modal_price"]))
            modal_q = float(chosen["modal_price"])
            price_kg = round(modal_q / 100.0, 2)
            mkt_name = chosen["market"]
            mkt_district = chosen["district"]
            rep_date = chosen["reporting_date"]
            est_rev = int(round(scaled_yield * price_kg))
            est_profit = int(est_rev - scaled_cost)
            price_available = True
            district_fallback = bool(mkt_res.get("district_fallback", False))
        else:
            modal_q = None
            price_kg = None
            mkt_name = "Unavailable"
            mkt_district = district or state
            rep_date = None
            est_rev = None
            est_profit = None
            price_available = False
            district_fallback = False

        hist_trend = (
            tr.get("direction", "unavailable")
            if tr
            else ("unavailable" if not price_available else "single_day_reported")
        )
        trend_chg = tr.get("change_percent") if tr else None
        vol_std = tr.get("volatility_std") if tr else None

        risk_level, risk_reason, reg_share_pct, reg_status, is_saturated = compute_market_risk(
            crop_name=veg_name,
            distribution_by_crop=regional_info["by_crop"],
            trend_change_pct=trend_chg,
            volatility_std=vol_std,
            price_available=price_available,
        )

        if rainfall_mm >= 8.0 and spec["water_level"] != "Low":
            reasons.append("Incoming rainfall reduces early irrigation pumping cost.")

        # Balance agronomic fit, profit, rotation hygiene, and oversupply risk cleanly
        profit_bonus = min(18.0, max(-8.0, (est_profit or 0) / 16000.0)) if is_suitable else -30.0
        saturation_penalty = -10.0 if risk_level == "High" else (-3.0 if risk_level == "Moderate" else 2.5)
        combined_rank_score = round((adjusted_suit * 0.85) + profit_bonus + saturation_penalty, 2)

        suit_tier = "optimal" if adjusted_suit >= 80 else ("good" if adjusted_suit >= 60 else "fair")
        suit_label = (
            "Optimal Fit"
            if adjusted_suit >= 80 and is_suitable
            else ("Good Fit" if adjusted_suit >= 60 and is_suitable else ("Resilient Fallback" if veg_name in fallback_added or not is_suitable else "Fair Fit"))
        )

        if rot_status == "beneficial":
            crop_tag = "Rotation Pick"
        elif spec["water_level"] == "Low" and water_availability_pct < 65.0:
            crop_tag = "Low Water"
        elif veg_name in fallback_added or not is_suitable:
            crop_tag = "Resilient Fallback"
        else:
            crop_tag = "Market Fit"

        explanation = (
            f"{veg_name} scored {adjusted_suit}% suitability ({suit_label}) with {risk_level} market risk. "
            + "; ".join(reasons[:2])
            + ". "
            + (
                f"Live wholesale rate is Rs {price_kg:.2f}/kg (Rs {modal_q:,.0f}/qtl at {mkt_name}, {rep_date}), "
                f"yielding an estimated net profit of Rs {est_profit:,} for {area:.2g} acre(s)."
                if price_available and est_profit is not None
                else "Live wholesale market price unavailable from Mandi API; profitability marked unavailable."
            )
        )

        npk_supplied = nitrogen_n is not None or phosphorus_p is not None or potassium_k is not None
        recommendations.append(
            {
                "vegetable": veg_name,
                "plant_family": get_crop_family(veg_name),
                "suitability_score": adjusted_suit,
                "suitability_tier": suit_tier,
                "suitability_label": suit_label,
                "crop_tag": crop_tag,
                "is_agronomically_suitable": is_suitable,
                "is_fallback": veg_name in fallback_added or not is_suitable,
                "ml_confidence_pct": round(prob_map.get(veg_name, 0.0) * 100.0, 1),
                "market_risk_level": risk_level,
                "market_risk_reason": risk_reason,
                "regional_share_pct": reg_share_pct,
                "regional_status": reg_status,
                "is_saturated": is_saturated,
                "rotation_status": rot_status,
                "rotation_note": rot_note,
                "current_modal_price": modal_q,
                "price_per_kg": price_kg,
                "market_name": mkt_name,
                "district": mkt_district,
                "district_fallback_to_state": district_fallback,
                "reporting_date": rep_date,
                "historical_price_trend": hist_trend,
                "trend_change_percent": trend_chg,
                "market_price_available": price_available,
                "cultivation_area_acres": round(area, 2),
                "estimated_cultivation_cost_inr": scaled_cost,
                "expected_yield_kg_acre": spec["yield_kg_acre"],
                "estimated_total_yield_kg": scaled_yield,
                "expected_yield_label": spec["yield_label"],
                "estimated_revenue_inr": est_rev,
                "estimated_profit_inr": est_profit,
                "water_requirement_level": spec["water_level"],
                "water_liters_acre_day": spec["water_l_acre_day"],
                "estimated_total_water_l_day": int(round(spec["water_l_acre_day"] * area)),
                "expected_harvest_period": spec["harvest_days"],
                "target_npk_kg_ha": spec["ideal_npk"],
                "measured_soil_nutrients_status": (
                    f"User soil lab input N:{nitrogen_n or '—'} P:{phosphorus_p or '—'} K:{potassium_k or '—'} kg/ha"
                    if npk_supplied
                    else "Unavailable (soil NPK probe not attached; live sensor readings use moisture, temp, humidity & pH)"
                ),
                "explanation": explanation,
                "_rank_score": combined_rank_score,
            }
        )

    recommendations.sort(
        key=lambda item: (item["is_agronomically_suitable"], item["_rank_score"]),
        reverse=True,
    )
    effective_limit = max(3, int(top_n))
    trimmed = []
    for idx, item in enumerate(recommendations[:effective_limit]):
        clean = {k: v for k, v in item.items() if k != "_rank_score"}
        clean["rank"] = idx + 1
        clean["is_best_recommendation"] = idx == 0 and bool(item["is_agronomically_suitable"])
        if idx == 0:
            clean["crop_tag"] = "Best Match"
        trimmed.append(clean)

    return {
        "status": "ok",
        "state": state,
        "district_requested": district,
        "location_note": f"{district + ', ' if district else ''}{state}",
        "farm_conditions_used": {
            "soil_moisture_pct": round(soil_moisture, 1),
            "temperature_c": round(temperature, 1),
            "humidity_pct": round(humidity, 1),
            "soil_ph": round(soil_ph, 2),
            "water_availability_pct": round(water_availability_pct, 1),
            "rainfall_24h_mm": round(rainfall_mm, 1),
            "soil_type": soil_type or "Loamy Soil",
            "cultivation_area_acres": round(area, 2),
            "soil_npk_measured": (
                f"User input N:{nitrogen_n or '—'} P:{phosphorus_p or '—'} K:{potassium_k or '—'} kg/ha"
                if (nitrogen_n is not None or phosphorus_p is not None or potassium_k is not None)
                else "Unavailable (no NPK sensor connected)"
            ),
        },
        "weather_context_used": {
            "condition": weather_condition or "Open-Meteo Weather Feed",
            "expected_rainfall_mm": round(rainfall_mm, 1),
            "rain_probability_pct": round(rain_probability_pct, 1),
            "wind_speed_kmh": round(wind_speed_kmh, 1),
            "forecast_max_temp_c": forecast_max_temp_c,
            "forecast_min_temp_c": forecast_min_temp_c,
        },
        "regional_distribution": regional_info,
        "saturation_alerts": regional_info["saturation_alerts"],
        "rotation_context": {
            "farmer_id": rotation_info["farmer_id"],
            "previous_crop": previous_cycles[0]["crop_name"] if previous_cycles else None,
            "previous_family": get_crop_family(previous_cycles[0]["crop_name"]) if previous_cycles else None,
            "records_count": rotation_info["count"],
        },
        "ml_engine": "scikit-learn RandomForest + Crop Rotation & Saturation Risk Guardrails",
        "economics_disclaimer": "Cultivation costs and yields are estimated regional averages; market prices come live from Karnataka Mandi API when available.",
        "mandi_api_status": comm_res.get("status", "unknown"),
        "recommendations": trimmed,
    }
