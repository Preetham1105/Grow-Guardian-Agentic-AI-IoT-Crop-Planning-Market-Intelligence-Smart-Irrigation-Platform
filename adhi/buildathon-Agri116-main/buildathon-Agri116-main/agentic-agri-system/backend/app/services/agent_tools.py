"""
Structured Agricultural Agent Tools used by the Ollama tool-calling agent
and deterministic diagnostic pipeline.
"""
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.ml.crop_predictor import predict_crop_recommendation
from app.models.entities import Alert, Farm
from app.services.alert_service import evaluate_farm_alerts
from app.services.fertilizer_service import analyze_fertilizer_needs
from app.services.iot_service import get_latest_reading
from app.services.irrigation_service import compute_irrigation_plan
from app.services.weather_service import get_weather_for_location


OLLAMA_TOOL_SCHEMAS: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_latest_sensor_readings",
            "description": "Retrieve latest measured or simulated IoT sensor telemetry (soil moisture, temperature, humidity, pH, light, NPK, water reserve) for the farm.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather_forecast",
            "description": "Fetch live or fallback current weather and 5-day rainfall forecast plus irrigation rain-hold advisory.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "recommend_suitable_crops",
            "description": "Run the trained Scikit-learn ML crop recommendation model using current soil NPK, temperature, humidity, pH, and rainfall.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_water_and_irrigation_plan",
            "description": "Analyze soil moisture deficit and weather forecast to create a safe, resource-optimized irrigation plan. Never turns on the physical pump automatically.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_fertilizer_and_resources",
            "description": "Evaluate soil NPK deficiencies for the active crop and recommend exact fertilizer dosages, organic alternatives, and wastage reduction steps.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "evaluate_soil_and_anomalies",
            "description": "Check all farm thresholds for abnormal conditions (low moisture, heat stress, unsuitable pH, excessive water usage, low tank) and return active alerts.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
]


async def execute_agent_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    db: Session,
    farm: Farm,
) -> Dict[str, Any]:
    latest = get_latest_reading(db, farm.id)

    if tool_name == "get_latest_sensor_readings":
        if not latest:
            return {"status": "no_readings", "farm_id": farm.id}
        return {
            "farm_id": farm.id,
            "farm_name": farm.name,
            "current_crop": farm.current_crop,
            "source": latest.source,
            "data_type": latest.data_type,
            "soil_moisture_pct": latest.soil_moisture,
            "temperature_c": latest.temperature,
            "humidity_pct": latest.humidity,
            "soil_ph": latest.soil_ph,
            "light_intensity_lux": latest.light_intensity,
            "nitrogen_mg_kg": latest.nitrogen,
            "phosphorus_mg_kg": latest.phosphorus,
            "potassium_mg_kg": latest.potassium,
            "rainfall_mm": latest.rainfall_mm,
            "water_available_liters": farm.water_available_liters,
            "recorded_at": latest.recorded_at.isoformat(),
        }

    if tool_name == "get_weather_forecast":
        weather = await get_weather_for_location(farm.location_name, farm.latitude, farm.longitude)
        return {
            "provider": weather.provider,
            "fallback_mode": weather.fallback_mode,
            "temperature_c": weather.temperature_c,
            "humidity_pct": weather.humidity_pct,
            "rainfall_mm": weather.rainfall_mm,
            "condition": weather.condition,
            "irrigation_advisory": weather.irrigation_advisory,
            "next_48h_rain_mm": round(sum(d.precipitation_mm for d in weather.forecast[:2]), 1),
        }

    if tool_name == "recommend_suitable_crops":
        n = latest.nitrogen if latest else 75.0
        p = latest.phosphorus if latest else 42.0
        k = latest.potassium if latest else 40.0
        temp = latest.temperature if latest else 26.0
        hum = latest.humidity if latest else 65.0
        ph = latest.soil_ph if latest else 6.5
        rain = latest.rainfall_mm if latest else 120.0
        return predict_crop_recommendation(n, p, k, temp, hum, ph, rain)

    if tool_name == "analyze_water_and_irrigation_plan":
        weather = await get_weather_for_location(farm.location_name, farm.latitude, farm.longitude)
        plan = compute_irrigation_plan(farm, latest, weather)
        return plan.model_dump()

    if tool_name == "analyze_fertilizer_and_resources":
        fert = analyze_fertilizer_needs(db, farm, latest, persist=False)
        return {
            "crop_name": fert.crop_name,
            "deficient_nutrients": fert.deficient_nutrients,
            "recommendations": [r.model_dump() for r in fert.recommendations],
            "wastage_reduction_tips": fert.wastage_reduction_tips,
            "estimated_wastage_reduction_pct": fert.estimated_wastage_reduction_pct,
        }

    if tool_name == "evaluate_soil_and_anomalies":
        if latest:
            evaluate_farm_alerts(db, farm, latest)
        active = (
            db.query(Alert)
            .filter(Alert.farm_id == farm.id, Alert.is_acknowledged == False)  # noqa: E712
            .all()
        )
        return {
            "anomaly_detected": len(active) > 0,
            "active_alerts_count": len(active),
            "alerts": [
                {
                    "type": a.alert_type,
                    "severity": a.severity,
                    "title": a.title,
                    "message": a.message,
                }
                for a in active[:6]
            ],
        }

    return {"error": f"Unknown tool: {tool_name}"}
