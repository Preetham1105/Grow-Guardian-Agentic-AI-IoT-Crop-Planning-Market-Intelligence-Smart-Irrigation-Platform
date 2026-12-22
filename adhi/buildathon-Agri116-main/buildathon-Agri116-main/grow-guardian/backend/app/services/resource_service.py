from typing import Any, Dict, List

from app.data.crop_catalog import VEGETABLE_CATALOG
from app.services.iot_service import get_farm_profile, get_latest_sensor, get_sensor_history
from app.services.pump_service import list_irrigation_history


def get_resource_optimization_report(farm_id: str = "farm-mandya-01") -> Dict[str, Any]:
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    sensor_hist = get_sensor_history(farm_id, limit=60)
    irr_events = list_irrigation_history(farm_id, limit=100)

    valid_runs = [e for e in irr_events if e.status in {"completed", "running", "emergency_stopped"}]
    total_water_liters = round(sum(e.estimated_water_liters for e in valid_runs), 1)
    total_pump_minutes = round(sum(e.duration_minutes for e in valid_runs), 1)
    irrigation_frequency = len(valid_runs)

    # Traditional flood irrigation uses ~1.45x water of threshold-based automated irrigation
    flood_baseline_liters = round(total_water_liters * 1.45, 1)
    water_saved_liters = round(max(0.0, flood_baseline_liters - total_water_liters), 1)

    crop_spec = VEGETABLE_CATALOG.get(farm.current_crop, VEGETABLE_CATALOG["Tomato"])
    target_n = sum(crop_spec["N"]) / 2.0
    target_p = sum(crop_spec["P"]) / 2.0
    target_k = sum(crop_spec["K"]) / 2.0

    cur_n = latest.nitrogen if latest else 78.0
    cur_p = latest.phosphorus if latest else 44.0
    cur_k = latest.potassium if latest else 46.0

    fertilizer_items = []
    for name, cur, tgt, product, organic in [
        ("Nitrogen (N)", cur_n, target_n, "Neem-Coated Urea", "Vermicompost + Azospirillum"),
        ("Phosphorus (P)", cur_p, target_p, "Single Super Phosphate (SSP)", "Rock Phosphate + PSB"),
        ("Potassium (K)", cur_k, target_k, "Muriate of Potash (MOP)", "Wood Ash / Potash Mobilizer"),
    ]:
        deficit = max(0.0, round(tgt - cur, 1))
        status = "deficient" if cur < tgt * 0.85 else ("excess" if cur > tgt * 1.2 else "optimal")
        dosage_kg = round(deficit * 1.8 * farm.area_hectares, 1) if status == "deficient" else 0.0
        fertilizer_items.append(
            {
                "nutrient": name,
                "current_mg_kg": round(cur, 1),
                "target_mg_kg": round(tgt, 1),
                "status": status,
                "estimated_product": product,
                "estimated_farm_dosage_kg": dosage_kg,
                "organic_alternative": organic,
                "data_label": "Current value from telemetry/soil profile; dosage is estimated.",
            }
        )

    soil_condition = "Healthy & Balanced"
    if latest:
        if latest.soil_ph < farm.ph_min_threshold or latest.soil_ph > farm.ph_max_threshold:
            soil_condition = f"pH Stress ({latest.soil_ph:.2f})"
        elif latest.soil_moisture < farm.moisture_min_threshold:
            soil_condition = f"Moisture Deficit ({latest.soil_moisture:.1f}%)"

    suggestions: List[str] = [
        f"Automated threshold irrigation saved an estimated {water_saved_liters:,.0f} L compared to flood irrigation.",
        "Use early-morning or evening drip cycles to cut evaporation loss by 18–25%.",
    ]
    if all(f["status"] != "deficient" for f in fertilizer_items):
        suggestions.append(
            f"NPK levels meet {farm.current_crop} targets — skip blanket fertilizer application to prevent runoff."
        )
    else:
        suggestions.append(
            "Apply split-dose fertigation only for deficient nutrients instead of uniform NPK broadcasting."
        )
    if latest and latest.soil_ph < farm.ph_min_threshold:
        suggestions.append("Apply agricultural lime to raise acidic soil pH so roots absorb existing NPK efficiently.")

    return {
        "farm_id": farm_id,
        "current_crop": farm.current_crop,
        "area_hectares": farm.area_hectares,
        "soil_condition": soil_condition,
        "water_consumption_liters": total_water_liters,
        "water_saved_vs_flood_liters": water_saved_liters,
        "irrigation_frequency": irrigation_frequency,
        "pump_operating_minutes": total_pump_minutes,
        "water_tank_liters": farm.water_tank_liters,
        "sensor_samples_logged": len(sensor_hist),
        "fertilizer_requirements": fertilizer_items,
        "ai_suggestions": suggestions,
        "transparency_note": "Pump runtime & moisture are measured/simulated telemetry; savings & fertilizer dosages are estimates.",
    }
