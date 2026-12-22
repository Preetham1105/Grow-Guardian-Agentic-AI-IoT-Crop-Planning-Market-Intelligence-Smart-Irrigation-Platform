"""
Agentic AI Crop Selection Service:
Combines Agricultural Suitability (Scikit-learn + Soil/Climate/Water constraints)
with Market Intelligence (Current Mandi Prices, 30-Day ML Trend, Cost, Yield, Profit).
Never recommends solely on market price when agronomic suitability or water fit is poor.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.firebase_client import rtdb
from app.data.crop_catalog import TARGET_VEGETABLES, VEGETABLE_CATALOG
from app.ml.crop_recommender import score_all_vegetables_agronomy
from app.ml.price_predictor import predict_vegetable_prices
from app.schemas.models import (
    CropSelectionRequest,
    CropSelectionResponse,
    VegetableRecommendationDetail,
)
from app.services.alert_service import create_alert
from app.services.iot_service import get_farm_profile, get_latest_sensor
from app.services.market_service import get_market_prices


async def run_agentic_crop_selection(req: CropSelectionRequest) -> CropSelectionResponse:
    farm = get_farm_profile(req.farm_id)
    latest = get_latest_sensor(req.farm_id)

    location = req.location or farm.location
    market_name = req.preferred_market or farm.preferred_market
    area_ha = req.area_hectares or farm.area_hectares
    water_avail = req.water_availability or farm.water_availability

    soil_moisture = req.soil_moisture if req.soil_moisture is not None else (latest.soil_moisture if latest else 45.0)
    soil_ph = req.soil_ph if req.soil_ph is not None else (latest.soil_ph if latest else 6.5)
    temperature = req.temperature if req.temperature is not None else (latest.temperature if latest else 27.5)
    humidity = req.humidity if req.humidity is not None else (latest.humidity if latest else 65.0)
    rainfall = req.rainfall if req.rainfall is not None else (latest.rainfall_mm if latest else 75.0)
    nitrogen = req.nitrogen if req.nitrogen is not None else (latest.nitrogen if latest else 85.0)
    phosphorus = req.phosphorus if req.phosphorus is not None else (latest.phosphorus if latest else 50.0)
    potassium = req.potassium if req.potassium is not None else (latest.potassium if latest else 55.0)

    agronomy_scores = score_all_vegetables_agronomy(
        nitrogen=nitrogen,
        phosphorus=phosphorus,
        potassium=potassium,
        temperature=temperature,
        humidity=humidity,
        soil_ph=soil_ph,
        rainfall=rainfall,
        soil_moisture=soil_moisture,
        water_availability=water_avail,
    )

    market_data = await get_market_prices(state=farm.state, market=market_name)
    price_by_veg: Dict[str, dict] = {}
    for row in market_data["prices"]:
        veg = row["vegetable"]
        if veg not in price_by_veg:
            price_by_veg[veg] = row

    candidates: List[VegetableRecommendationDetail] = []
    for veg in TARGET_VEGETABLES:
        spec = VEGETABLE_CATALOG[veg]
        agro = agronomy_scores[veg]
        suitability = agro["suitability_score"]

        mkt_row = price_by_veg.get(veg, {})
        current_price = float(mkt_row.get("modal_price_quintal", 2500.0))
        is_live_price = bool(mkt_row.get("is_live", False))
        price_date = str(mkt_row.get("arrival_date", market_data["last_updated_date"]))

        pred = predict_vegetable_prices(veg, market=market_name, persist_to_firebase=False)
        trend_pct_30d = pred.horizons[-1].pct_change_from_latest if pred.horizons else 0.0
        trend_label = pred.trend_direction

        expected_yield = round(spec["expected_yield_quintals_per_ha"] * area_ha, 1)
        cultivation_cost = round(spec["cultivation_cost_per_ha_inr"] * area_ha, 0)
        water_cycle_liters = round(spec["water_liters_per_ha_cycle"] * area_ha, 0)

        # Conservative revenue estimate blending current modal price with 30-day trend signal (capped +/-15%)
        trend_adj = max(-0.15, min(0.15, trend_pct_30d / 100.0))
        effective_price = current_price * (1.0 + 0.5 * trend_adj)
        estimated_revenue = round(expected_yield * effective_price, 0)
        estimated_profit = round(estimated_revenue - cultivation_cost, 0)

        # Normalize profit score (0-100)
        profit_per_ha = estimated_profit / max(0.2, area_ha)
        profit_score = max(0.0, min(100.0, (profit_per_ha / 450000.0) * 100.0))
        trend_bonus = max(-10.0, min(12.0, trend_pct_30d * 0.6))

        # Agronomic gate: crops with <55 suitability or severe water mismatch are heavily penalized
        agronomy_gate = 1.0 if suitability >= 60.0 else (0.55 if suitability >= 45.0 else 0.25)
        combined_score = round(
            (0.58 * suitability + 0.32 * profit_score + 0.10 * (50.0 + trend_bonus)) * agronomy_gate,
            2,
        )

        explanation = (
            f"{veg} matches {location} conditions ({suitability:.1f}% agricultural suitability: "
            f"pH {soil_ph:.1f}, {temperature:.1f}°C, water availability '{water_avail}' vs {spec['water_need_level']} water need). "
            f"At {market_name} mandi price ₹{current_price:,.0f}/qtl ({trend_label}, {trend_pct_30d:+.1f}% 30d trend), "
            f"{area_ha:.1f} ha yields an estimated {expected_yield:.0f} qtl (~₹{estimated_profit:,.0f} est. profit over {spec['harvest_days']} days)."
        )

        candidates.append(
            VegetableRecommendationDetail(
                vegetable=veg,
                agricultural_suitability_score=suitability,
                current_modal_price_quintal=current_price,
                price_source_is_live=is_live_price,
                price_last_updated=price_date,
                historical_price_trend=trend_label,
                trend_pct_30d=trend_pct_30d,
                estimated_cultivation_cost_inr=cultivation_cost,
                expected_yield_quintals=expected_yield,
                estimated_revenue_inr=estimated_revenue,
                estimated_profit_inr=estimated_profit,
                water_requirement_level=spec["water_need_level"],
                water_requirement_liters_cycle=water_cycle_liters,
                estimated_harvest_days=spec["harvest_days"],
                combined_score=combined_score,
                explanation=explanation,
            )
        )

    candidates.sort(key=lambda c: c.combined_score, reverse=True)
    best = candidates[0]
    alternatives = candidates[1:4]
    now_iso = datetime.now(timezone.utc).isoformat()

    decision_payload = {
        "farm_id": req.farm_id,
        "location": location,
        "market_name": market_name,
        "inputs": {
            "soil_moisture": soil_moisture,
            "soil_ph": soil_ph,
            "temperature": temperature,
            "humidity": humidity,
            "rainfall": rainfall,
            "water_availability": water_avail,
            "area_hectares": area_ha,
        },
        "best_vegetable": best.model_dump(),
        "alternatives": [a.model_dump() for a in alternatives],
        "created_at": now_iso,
    }
    rec_id = rtdb.push(f"crop_recommendations/{req.farm_id}", decision_payload)
    rtdb.push(
        f"ai_decisions/{req.farm_id}",
        {
            "farm_id": req.farm_id,
            "decision_type": "crop_selection",
            "recommended_vegetable": best.vegetable,
            "suitability_score": best.agricultural_suitability_score,
            "estimated_profit_inr": best.estimated_profit_inr,
            "summary": best.explanation,
            "created_at": now_iso,
        },
    )

    if best.vegetable.lower() != farm.current_crop.lower():
        create_alert(
            farm.farm_id,
            "crop_planning_recommendation",
            "info",
            f"Crop Opportunity: {best.vegetable}",
            f"AI Crop Selection suggests {best.vegetable} ({best.agricultural_suitability_score:.0f}% fit, est. profit ₹{best.estimated_profit_inr:,.0f}) for next cycle.",
            "combined_score",
            best.combined_score,
            70.0,
            dedupe_hours=12,
        )

    return CropSelectionResponse(
        decision_id=rec_id,
        farm_id=req.farm_id,
        location=location,
        market_name=market_name,
        best_vegetable=best,
        alternatives=alternatives,
        estimate_disclaimer=(
            "ESTIMATE NOTICE: Yields, cultivation costs, revenue, and profits are agronomic & economic estimates "
            "subject to actual weather, pest management, input costs, and real mandi sale prices at harvest."
        ),
        created_at=now_iso,
    )
