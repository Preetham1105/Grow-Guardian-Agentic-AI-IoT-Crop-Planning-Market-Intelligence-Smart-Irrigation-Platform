"""Multi-step Agentic AI reasoning pipeline for sustainable crop planning & irrigation."""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field

try:
    from google import genai
    from google.genai import types
except ImportError:  # pragma: no cover - optional runtime dependency fallback
    genai = None  # type: ignore[assignment]
    types = None  # type: ignore[assignment]

try:
    from backend.weather_service import get_weather_forecast
except ImportError:
    from weather_service import get_weather_forecast

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

logger = logging.getLogger(__name__)

_PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key_here",
    "your_openai_api_key_here",
    "your_api_key_here",
    "demo",
    "none",
    "null",
}


# ---------------------------------------------------------------------------
# Structured Output Schemas (used by Gemini API and normalized for dashboard)
# ---------------------------------------------------------------------------


class FieldAssessmentSchema(BaseModel):
    moisture_status: str = Field(
        description="Moisture level label: critically_dry, dry, moderate, optimal, or saturated."
    )
    moisture_trend: str = Field(
        description="Trend from recent SQLite readings: rising, falling, or stable."
    )
    moisture_delta_pct: float = Field(
        description="Change in soil moisture percentage across recent readings."
    )
    ph_status: str = Field(
        description="Soil pH status: strongly_acidic, slightly_acidic, optimal_neutral, slightly_alkaline, or strongly_alkaline."
    )
    evapotranspiration_risk: str = Field(
        description="Evapotranspiration water-loss risk: low, moderate, or high."
    )
    rain_expected_soon: bool = Field(
        description="True if significant rainfall is forecast in the next 24 hours."
    )
    field_health_score: int = Field(
        description="Overall field health score from 0 to 100."
    )
    assessment_summary: str = Field(
        description="Concise 2-sentence agronomic summary of current field and climate conditions."
    )


class CropRecommendationSchema(BaseModel):
    crop_name: str = Field(description="Crop name tailored for Indian agriculture.")
    suitability_score: int = Field(description="Suitability percentage from 0 to 100.")
    ideal_ph: str = Field(description="Recommended soil pH range, e.g. '6.0 - 7.5'.")
    planting_window: str = Field(
        description="Indian season and planting months, e.g. 'Rabi (Oct - Dec)'."
    )
    expected_yield: str = Field(
        default="4.5 - 5.5 t/ha",
        description="Typical Indian harvest yield range, e.g. '85 - 105 t/ha' or '2.8 - 3.2 t/ha'.",
    )
    water_l_acre_day: int = Field(
        default=7500,
        description="Estimated crop daily water requirement in Liters/acre/day.",
    )
    npk_ratio: str = Field(
        default="100:50:50 kg/ha",
        description="Recommended N:P:K fertilizer ratio in kg/ha.",
    )
    reason: str = Field(
        description="Why this crop suits or requires care under current soil and climate metrics."
    )


class NPKPlanSchema(BaseModel):
    nitrogen_kg_ha: int = Field(description="Recommended Nitrogen dosage in kg/ha.")
    phosphorus_kg_ha: int = Field(description="Recommended Phosphorus dosage in kg/ha.")
    potassium_kg_ha: int = Field(description="Recommended Potassium dosage in kg/ha.")
    ratio_summary: str = Field(description="Formatted NPK ratio summary, e.g. '120:60:50 kg/ha'.")
    soil_amendment: str = Field(
        description="Practical soil pH or organic amendment recommendation for Indian farmers."
    )


class WaterPlanSchema(BaseModel):
    estimated_liters_per_acre_day: int = Field(
        description="Estimated daily crop water requirement in liters per acre per day."
    )
    irrigation_method_tip: str = Field(
        description="Sustainable irrigation method tip (e.g. drip, SRI, furrow scheduling)."
    )
    daily_schedule_note: str = Field(
        description="Best time-of-day watering recommendation to minimize evaporation."
    )


class CropResourcePlanSchema(BaseModel):
    indian_season: str = Field(description="Current Indian cropping season (Kharif, Rabi, or Zaid).")
    primary_recommended_crop: str = Field(description="Top recommended crop name.")
    recommended_crops: list[CropRecommendationSchema] = Field(
        description="Top 3 to 4 suitable Indian crops sorted by suitability score."
    )
    water_plan: WaterPlanSchema
    npk_plan: NPKPlanSchema


class AlertSchema(BaseModel):
    severity: Literal["info", "warning", "critical"] = Field(
        description="Alert severity level: info, warning, or critical."
    )
    title: str = Field(description="Short farmer-friendly alert title.")
    message: str = Field(description="Actionable alert message in plain language.")


class IrrigationActionSchema(BaseModel):
    pump_command: bool = Field(
        description="True to turn the water pump ON, False to keep/turn it OFF."
    )
    duration_sec: int = Field(
        description="Recommended irrigation duration in seconds (0 if pump_command is False)."
    )
    decision_reason: str = Field(
        description="Clear explanation for turning pump ON or skipping irrigation."
    )
    water_saving_note: str = Field(
        description="Resource sustainability note describing water conserved or delivered."
    )


class ReasoningStepSchema(BaseModel):
    step_number: int = Field(description="Pipeline step number (1, 2, or 3).")
    step_name: str = Field(description="Name of the reasoning stage.")
    summary: str = Field(description="One-line outcome of this reasoning step.")
    details: list[str] = Field(description="Bullet points detailing checks and calculations.")


class AgenticPipelineOutput(BaseModel):
    step1_field_assessment: FieldAssessmentSchema
    step2_crop_plan: CropResourcePlanSchema
    step3_irrigation_action: IrrigationActionSchema
    critical_alerts: list[AlertSchema]
    reasoning_trace: list[ReasoningStepSchema]
    ai_summary: str = Field(
        description="Concise 1 to 2 sentence summary for ESP32 logs and farmer dashboard banner."
    )


# ---------------------------------------------------------------------------
# Indian Agriculture Crop Knowledge Base (Mandya / Cauvery & Pan-India)
# ---------------------------------------------------------------------------

_INDIAN_CROP_CATALOG: list[dict[str, Any]] = [
    {
        "crop_name": "Sugarcane (Co-86032 / Mandya Special)",
        "ph_min": 6.0,
        "ph_max": 7.8,
        "temp_min": 20.0,
        "temp_max": 37.0,
        "moisture_min": 50.0,
        "moisture_max": 80.0,
        "seasons": ["Rabi", "Kharif", "Zaid"],
        "planting_window": "Eksali (Jan - Feb) / Adsali (Jul - Aug) / Special Oct-Nov",
        "expected_yield": "90 - 115 t/ha",
        "water_l_acre_day": 15500,
        "npk": (250, 100, 125),
        "method_tip": "Sub-surface drip irrigation with trash mulching saves ~40% water.",
    },
    {
        "crop_name": "Finger Millet / Ragi (GPU-28)",
        "ph_min": 5.0,
        "ph_max": 7.5,
        "temp_min": 18.0,
        "temp_max": 35.0,
        "moisture_min": 25.0,
        "moisture_max": 55.0,
        "seasons": ["Kharif", "Rabi", "Zaid"],
        "planting_window": "Kharif (Jun - Aug) & Irrigated Rabi/Summer (Nov - Feb)",
        "expected_yield": "2.8 - 3.4 t/ha",
        "water_l_acre_day": 6200,
        "npk": (50, 40, 25),
        "method_tip": "Highly drought-resilient Karnataka staple; protective irrigation only at flowering.",
    },
    {
        "crop_name": "Paddy / Rice (SRI Method)",
        "ph_min": 5.5,
        "ph_max": 7.2,
        "temp_min": 21.0,
        "temp_max": 36.0,
        "moisture_min": 58.0,
        "moisture_max": 90.0,
        "seasons": ["Kharif", "Rabi"],
        "planting_window": "Kharif (Jun - Aug) & Summer/Rabi (Dec - Feb)",
        "expected_yield": "5.8 - 6.8 t/ha",
        "water_l_acre_day": 11500,
        "npk": (100, 50, 50),
        "method_tip": "Use Alternate Wetting & Drying (AWD) / SRI to reduce water use by 30%.",
    },
    {
        "crop_name": "Maize / Makka (Hybrid)",
        "ph_min": 5.8,
        "ph_max": 7.3,
        "temp_min": 18.0,
        "temp_max": 33.0,
        "moisture_min": 40.0,
        "moisture_max": 68.0,
        "seasons": ["Kharif", "Rabi"],
        "planting_window": "Kharif (Jun - Jul) & Rabi (Oct - Nov)",
        "expected_yield": "5.5 - 6.5 t/ha",
        "water_l_acre_day": 8800,
        "npk": (120, 60, 40),
        "method_tip": "Ridge-and-furrow irrigation prevents waterlogging around maize roots.",
    },
    {
        "crop_name": "Chickpea / Bengal Gram",
        "ph_min": 6.0,
        "ph_max": 7.8,
        "temp_min": 15.0,
        "temp_max": 30.0,
        "moisture_min": 26.0,
        "moisture_max": 52.0,
        "seasons": ["Rabi"],
        "planting_window": "Rabi (Oct - Dec)",
        "expected_yield": "1.8 - 2.4 t/ha",
        "water_l_acre_day": 4800,
        "npk": (20, 40, 20),
        "method_tip": "Low-water nitrogen-fixing legume; avoid over-irrigation to prevent wilt.",
    },
    {
        "crop_name": "Groundnut / Peanut (TMV-2)",
        "ph_min": 6.0,
        "ph_max": 7.2,
        "temp_min": 21.0,
        "temp_max": 34.0,
        "moisture_min": 32.0,
        "moisture_max": 58.0,
        "seasons": ["Kharif", "Rabi", "Zaid"],
        "planting_window": "Kharif (Jun - Jul) & Rabi/Summer (Nov - Jan)",
        "expected_yield": "2.2 - 2.9 t/ha",
        "water_l_acre_day": 7200,
        "npk": (25, 50, 40),
        "method_tip": "Sprinkler irrigation during pegging and pod formation boosts yield.",
    },
    {
        "crop_name": "Tomato / Solanaceous Vegetables",
        "ph_min": 6.0,
        "ph_max": 7.0,
        "temp_min": 18.0,
        "temp_max": 31.0,
        "moisture_min": 45.0,
        "moisture_max": 72.0,
        "seasons": ["Rabi", "Kharif", "Zaid"],
        "planting_window": "Rabi (Oct - Jan) & Mild Summer (Feb - Mar)",
        "expected_yield": "32 - 42 t/ha",
        "water_l_acre_day": 8400,
        "npk": (120, 80, 80),
        "method_tip": "Drip fertigation with plastic mulch minimizes fruit cracking and evaporation.",
    },
    {
        "crop_name": "Red Gram / Tur / Arhar",
        "ph_min": 5.5,
        "ph_max": 7.6,
        "temp_min": 20.0,
        "temp_max": 36.0,
        "moisture_min": 28.0,
        "moisture_max": 55.0,
        "seasons": ["Kharif", "Rabi"],
        "planting_window": "Kharif (Jun - Jul) / Short-duration Sep-Nov",
        "expected_yield": "1.6 - 2.1 t/ha",
        "water_l_acre_day": 5600,
        "npk": (25, 50, 25),
        "method_tip": "Deep-rooted pulse crop; ideal for low-moisture intercropping with Ragi.",
    },
    {
        "crop_name": "Pearl Millet / Bajra",
        "ph_min": 6.5,
        "ph_max": 8.4,
        "temp_min": 22.0,
        "temp_max": 39.0,
        "moisture_min": 20.0,
        "moisture_max": 50.0,
        "seasons": ["Kharif", "Zaid"],
        "planting_window": "Kharif (Jun - Jul) & Summer (Feb - Mar)",
        "expected_yield": "2.4 - 3.0 t/ha",
        "water_l_acre_day": 5200,
        "npk": (60, 30, 20),
        "method_tip": "Tolerates higher alkalinity and heat stress with minimal supplemental water.",
    },
    {
        "crop_name": "Pineapple / Acid-Tolerant Cardamom-Pepper",
        "ph_min": 4.5,
        "ph_max": 5.8,
        "temp_min": 20.0,
        "temp_max": 33.0,
        "moisture_min": 45.0,
        "moisture_max": 75.0,
        "seasons": ["Kharif", "Rabi", "Zaid"],
        "planting_window": "Monsoon onset (May - Aug) or Irrigated (Oct - Nov)",
        "expected_yield": "38 - 45 t/ha",
        "water_l_acre_day": 7800,
        "npk": (110, 40, 110),
        "method_tip": "Suited to acidic soils; pair with drip irrigation and organic leaf mulch.",
    },
]


def _get_indian_season() -> tuple[str, str]:
    """Return current Indian agricultural season name and full window label."""
    now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    month = now_ist.month
    if month in (6, 7, 8, 9):
        return "Kharif", "Kharif (Jun - Oct | Monsoon Season)"
    if month in (10, 11, 12, 1, 2):
        return "Rabi", "Rabi (Oct - Mar | Post-Monsoon / Winter)"
    return "Zaid", "Zaid (Mar - Jun | Summer Season)"


def _is_valid_api_key(api_key: str | None) -> bool:
    if not api_key:
        return False
    return api_key.strip().lower() not in _PLACEHOLDER_KEYS


# ---------------------------------------------------------------------------
# Step 1: Field & Climate Assessment
# ---------------------------------------------------------------------------


def step1_field_and_climate_assessment(
    sensor_data: dict[str, Any],
    recent_history: list[dict[str, Any]],
    weather_data: dict[str, Any] | None,
    *,
    moisture_trigger: float = 42.0,
    moisture_target: float = 62.0,
) -> dict[str, Any]:
    """Analyze live telemetry (moisture, temp, humidity, pH), history trends, and 24h weather."""
    soil_moisture = float(sensor_data["soil_moisture"])
    temperature = float(sensor_data["temperature"])
    humidity = float(sensor_data["humidity"])
    soil_ph = float(sensor_data["soil_ph"])

    # Recent moisture trend from SQLite history (chronological list)
    hist_moistures = [float(r["soil_moisture"]) for r in recent_history if "soil_moisture" in r]
    if hist_moistures:
        baseline = hist_moistures[0] if len(hist_moistures) >= 3 else hist_moistures[-1]
        if len(hist_moistures) >= 3:
            earlier_avg = sum(hist_moistures[:-1]) / len(hist_moistures[:-1])
            delta_pct = round(soil_moisture - earlier_avg, 2)
        else:
            delta_pct = round(soil_moisture - baseline, 2)
    else:
        delta_pct = 0.0

    if delta_pct >= 1.5:
        moisture_trend = "rising"
    elif delta_pct <= -1.5:
        moisture_trend = "falling"
    else:
        moisture_trend = "stable"

    if soil_moisture < 25.0:
        moisture_status = "critically_dry"
    elif soil_moisture < moisture_trigger:
        moisture_status = "dry"
    elif soil_moisture < moisture_target:
        moisture_status = "moderate"
    elif soil_moisture <= 75.0:
        moisture_status = "optimal"
    else:
        moisture_status = "saturated"

    if soil_ph < 5.5:
        ph_status = "strongly_acidic"
    elif soil_ph < 6.2:
        ph_status = "slightly_acidic"
    elif soil_ph <= 7.3:
        ph_status = "optimal_neutral"
    elif soil_ph <= 8.0:
        ph_status = "slightly_alkaline"
    else:
        ph_status = "strongly_alkaline"

    # Evapotranspiration risk assessment factoring temperature and humidity
    et_score = 0
    if temperature >= 38.0:
        et_score += 3
    elif temperature >= 32.0:
        et_score += 2
    elif temperature >= 28.0:
        et_score += 1
    if humidity <= 45.0:
        et_score += 2
    elif humidity <= 60.0:
        et_score += 1

    current_wx = (weather_data.get("current") or {}) if isinstance(weather_data, dict) else {}
    wind_kmh = float(current_wx.get("wind_speed_kmh", 0.0) or 0.0)
    if wind_kmh >= 24.0:
        et_score += 1

    if et_score >= 4:
        et_risk = "high"
    elif et_score >= 2:
        et_risk = "moderate"
    else:
        et_risk = "low"

    forecast_24h = (weather_data.get("forecast_24h") or {}) if isinstance(weather_data, dict) else {}
    rain_prob = float(forecast_24h.get("rain_probability_percent", 0.0) or 0.0)
    expected_rain_mm = float(forecast_24h.get("expected_rain_mm", 0.0) or 0.0)
    rain_expected_soon = rain_prob >= 60.0 or expected_rain_mm >= 5.0

    # Composite field health score (0-100)
    health_score = 100
    if moisture_status == "critically_dry":
        health_score -= 35
    elif moisture_status == "dry":
        health_score -= 18
    elif moisture_status == "saturated":
        health_score -= 15
    elif moisture_status == "moderate":
        health_score -= 5

    if ph_status in ("strongly_acidic", "strongly_alkaline"):
        health_score -= 22
    elif ph_status in ("slightly_acidic", "slightly_alkaline"):
        health_score -= 8

    if temperature > 36.0 or temperature < 12.0:
        health_score -= 12
    if et_risk == "high" and moisture_status in ("dry", "critically_dry"):
        health_score -= 8

    health_score = max(10, min(100, health_score))

    assessment_summary = (
        f"Soil moisture is {soil_moisture:.1f}% ({moisture_status.replace('_', ' ')}, "
        f"trend {moisture_trend} {delta_pct:+.1f}%) at pH {soil_ph:.2f} ({ph_status.replace('_', ' ')}), "
        f"climate {temperature:.1f}°C / {humidity:.0f}% RH. "
        f"24h weather shows {rain_prob:.0f}% rain probability ({expected_rain_mm:.1f} mm) "
        f"with {et_risk} evapotranspiration demand."
    )

    return {
        "moisture_status": moisture_status,
        "moisture_trend": moisture_trend,
        "moisture_delta_pct": delta_pct,
        "recent_readings_analyzed": len(hist_moistures),
        "ph_status": ph_status,
        "evapotranspiration_risk": et_risk,
        "rain_probability_24h": rain_prob,
        "expected_rain_mm_24h": expected_rain_mm,
        "rain_expected_soon": rain_expected_soon,
        "wind_speed_kmh": wind_kmh,
        "weather_available": bool(weather_data.get("available", True)) if isinstance(weather_data, dict) else False,
        "field_health_score": health_score,
        "assessment_summary": assessment_summary,
    }


# ---------------------------------------------------------------------------
# Step 2: Crop Planning & Resource Estimation
# ---------------------------------------------------------------------------


def step2_crop_and_resource_planning(
    sensor_data: dict[str, Any],
    step1: dict[str, Any],
) -> dict[str, Any]:
    """Recommend Indian crops, planting windows, water demand, and NPK plans."""
    soil_moisture = float(sensor_data["soil_moisture"])
    temperature = float(sensor_data["temperature"])
    humidity = float(sensor_data["humidity"])
    soil_ph = float(sensor_data["soil_ph"])
    season_short, season_label = _get_indian_season()

    scored_crops: list[dict[str, Any]] = []
    for crop in _INDIAN_CROP_CATALOG:
        score = 100.0
        notes: list[str] = []

        # pH suitability penalty
        if crop["ph_min"] <= soil_ph <= crop["ph_max"]:
            notes.append(f"pH {soil_ph:.1f} fits ideal range ({crop['ph_min']}-{crop['ph_max']})")
        else:
            ph_diff = min(abs(soil_ph - crop["ph_min"]), abs(soil_ph - crop["ph_max"]))
            score -= min(45.0, ph_diff * 26.0)
            notes.append(f"pH {soil_ph:.1f} is outside ideal {crop['ph_min']}-{crop['ph_max']}")

        # Temperature suitability penalty
        if crop["temp_min"] <= temperature <= crop["temp_max"]:
            notes.append(f"temp {temperature:.1f} C matches crop window")
        else:
            t_diff = min(abs(temperature - crop["temp_min"]), abs(temperature - crop["temp_max"]))
            score -= min(30.0, t_diff * 3.5)
            notes.append(f"temp {temperature:.1f} C adds mild thermal stress")

        # Moisture suitability penalty
        if crop["moisture_min"] <= soil_moisture <= crop["moisture_max"]:
            notes.append("moisture aligns well")
        else:
            m_diff = min(
                abs(soil_moisture - crop["moisture_min"]),
                abs(soil_moisture - crop["moisture_max"]),
            )
            score -= min(25.0, m_diff * 0.75)
            if soil_moisture < crop["moisture_min"]:
                notes.append("requires scheduled irrigation support")
            else:
                notes.append("needs good drainage at current moisture")

        # Seasonal bonus/penalty
        if season_short in crop["seasons"]:
            score += 4.0
            notes.append(f"well-suited for {season_short}")
        else:
            score -= 12.0
            notes.append(f"off-season for {season_short}")

        final_score = int(max(15, min(99, round(score))))
        c_n, c_p, c_k = crop["npk"]
        scored_crops.append(
            {
                "_crop": crop,
                "crop_name": crop["crop_name"],
                "suitability_score": final_score,
                "ideal_ph": f"{crop['ph_min']} - {crop['ph_max']}",
                "planting_window": crop["planting_window"],
                "expected_yield": crop["expected_yield"],
                "water_l_acre_day": crop["water_l_acre_day"],
                "npk_ratio": f"{c_n}:{c_p}:{c_k} kg/ha",
                "reason": "; ".join(notes[:3]).capitalize() + ".",
            }
        )

    scored_crops.sort(key=lambda item: item["suitability_score"], reverse=True)
    top_crops = [
        {k: v for k, v in item.items() if k != "_crop"}
        for item in scored_crops[:4]
    ]
    primary_entry = scored_crops[0]["_crop"]

    # Adjust daily water estimate based on live evapotranspiration & humidity
    et_multiplier = 1.0
    if step1["evapotranspiration_risk"] == "high":
        et_multiplier = 1.18
    elif step1["evapotranspiration_risk"] == "low":
        et_multiplier = 0.88
    if humidity >= 78.0:
        et_multiplier *= 0.92

    est_water_l = int(round(primary_entry["water_l_acre_day"] * et_multiplier / 50.0) * 50)

    n_kg, p_kg, k_kg = primary_entry["npk"]
    if soil_ph < 5.8:
        amendment = (
            f"Soil is acidic (pH {soil_ph:.2f}). Apply 250-400 kg/acre agricultural lime "
            "(CaCO3) and 2 tonnes/acre FYM/vermicompost before basal NPK application."
        )
    elif soil_ph > 7.6:
        amendment = (
            f"Soil is alkaline (pH {soil_ph:.2f}). Apply 200-350 kg/acre agricultural gypsum "
            "(CaSO4) with green manure/compost to improve micronutrient availability."
        )
    else:
        amendment = (
            f"Soil pH ({soil_ph:.2f}) is optimal for nutrient uptake. Pair basal NPK with "
            "2 tonnes/acre enriched vermicompost and neem cake for sustained soil carbon."
        )

    if step1["evapotranspiration_risk"] == "high":
        schedule_note = "Irrigate early morning (05:30 - 08:00 IST) or dusk to cut evaporation loss by 25%."
    else:
        schedule_note = "Morning irrigation (06:00 - 09:00 IST) supports root uptake without fungal risk."

    return {
        "indian_season": season_label,
        "primary_recommended_crop": primary_entry["crop_name"],
        "recommended_crops": top_crops,
        "water_plan": {
            "estimated_liters_per_acre_day": est_water_l,
            "irrigation_method_tip": primary_entry["method_tip"],
            "daily_schedule_note": schedule_note,
        },
        "npk_plan": {
            "nitrogen_kg_ha": n_kg,
            "phosphorus_kg_ha": p_kg,
            "potassium_kg_ha": k_kg,
            "ratio_summary": f"{n_kg}:{p_kg}:{k_kg} kg/ha (N:P:K)",
            "soil_amendment": amendment,
        },
    }


# ---------------------------------------------------------------------------
# Step 3: Autonomous Irrigation & Action Planner
# ---------------------------------------------------------------------------


def step3_autonomous_irrigation_planner(
    sensor_data: dict[str, Any],
    step1: dict[str, Any],
    step2: dict[str, Any],
    *,
    moisture_trigger: float = 42.0,
    moisture_target: float = 58.0,
    max_runtime_safety_sec: int = 900,
) -> dict[str, Any]:
    """Decide autonomous pump command, irrigation duration, alerts, and reasoning trace."""
    soil_moisture = float(sensor_data["soil_moisture"])
    temperature = float(sensor_data["temperature"])
    soil_ph = float(sensor_data["soil_ph"])
    pump_active = bool(sensor_data["pump_active"])

    rain_prob = step1["rain_probability_24h"]
    rain_mm = step1["expected_rain_mm_24h"]
    rain_expected = step1["rain_expected_soon"]
    trend = step1["moisture_trend"]
    et_risk = step1["evapotranspiration_risk"]

    pump_command = False
    duration_sec = 0

    if soil_moisture >= max(60.0, moisture_target):
        pump_command = False
        duration_sec = 0
        decision_reason = (
            f"Soil moisture ({soil_moisture:.1f}%) reached target moisture capacity ({moisture_target:.0f}%). "
            "Pump remains OFF to prevent waterlogging and nutrient leaching."
        )
        water_saving_note = "Saved ~450 L/acre by holding irrigation at optimal root-zone moisture."
    elif rain_expected and soil_moisture >= 20.0:
        pump_command = False
        duration_sec = 0
        decision_reason = (
            f"Rain Delay active: skipping irrigation despite {soil_moisture:.1f}% soil moisture because "
            f"{rain_prob:.0f}% rain probability ({rain_mm:.1f} mm expected) is forecast in the next 24h."
        )
        water_saving_note = (
            f"Rain-delay automation conserved ~600 L/acre ahead of incoming {rain_mm:.1f} mm rainfall."
        )
    elif soil_moisture < moisture_trigger or (
        soil_moisture < (moisture_trigger + 6.0) and (et_risk == "high" or temperature >= 38.0)
    ):
        pump_command = True
        deficit = max(4.0, moisture_target - soil_moisture)
        et_bonus = 1.15 if et_risk == "high" else 1.0
        duration_sec = int(min(max_runtime_safety_sec, max(120, round(deficit * 18.0 * et_bonus / 10.0) * 10)))
        if rain_expected and soil_moisture < 20.0:
            decision_reason = (
                f"Critical wilting safeguard: soil moisture ({soil_moisture:.1f}%) is below 20%, "
                f"so a brief {duration_sec}s survival pulse is triggered despite rain outlook."
            )
            water_saving_note = "Limited to survival pulse to bridge until expected rainfall arrives."
        else:
            decision_reason = (
                f"Soil moisture ({soil_moisture:.1f}%, trend {trend}) below {moisture_trigger:.0f}% threshold "
                f"at {temperature:.1f}°C with low 24h rain risk ({rain_prob:.0f}%). "
                f"Activating pump for {duration_sec}s (safety cap {max_runtime_safety_sec}s) to reach {moisture_target:.0f}%."
            )
            water_saving_note = (
                f"Precision-metered {duration_sec}s cycle avoids continuous pumping beyond {moisture_target:.0f}% target."
            )
    elif pump_active and soil_moisture < (moisture_target - 2.0):
        pump_command = True
        deficit = max(3.0, moisture_target - soil_moisture)
        duration_sec = int(min(300, max(120, round(deficit * 16.0 / 10.0) * 10)))
        decision_reason = (
            f"Continuing active irrigation cycle (moisture {soil_moisture:.1f}%) smoothly toward "
            f"{moisture_target:.0f}% target to avoid pump short-cycling."
        )
        water_saving_note = "Hysteresis control protects pump hardware and ensures uniform root wetting."
    else:
        pump_command = False
        duration_sec = 0
        decision_reason = (
            f"Soil moisture ({soil_moisture:.1f}%, trend {trend}) is within healthy operating band "
            f"(trigger {moisture_trigger:.0f}%, target {moisture_target:.0f}%)."
        )
        water_saving_note = "Zero unnecessary pumping while maintaining healthy crop transpiration."

    alerts: list[dict[str, str]] = []
    if soil_moisture < 25.0:
        alerts.append(
            {
                "severity": "critical",
                "title": "Critical Soil Moisture Deficit",
                "message": (
                    f"Moisture dropped to {soil_moisture:.1f}%. Immediate irrigation required "
                    f"to protect {step2['primary_recommended_crop']} roots from wilting."
                ),
            }
        )
    elif soil_moisture < moisture_trigger and rain_expected:
        alerts.append(
            {
                "severity": "info",
                "title": "Rain-Delay Water Conservation Active",
                "message": (
                    f"Soil is dry ({soil_moisture:.1f}%), but {rain_prob:.0f}% rainfall probability "
                    f"({rain_mm:.1f} mm) within 24h allows safely skipping irrigation."
                ),
            }
        )
    elif soil_moisture >= 78.0:
        alerts.append(
            {
                "severity": "warning",
                "title": "High Soil Saturation / Waterlogging Risk",
                "message": (
                    f"Soil moisture reached {soil_moisture:.1f}%. Keep field drainage channels clear "
                    "to avoid root hypoxia."
                ),
            }
        )

    if soil_ph < 5.5:
        alerts.append(
            {
                "severity": "warning",
                "title": "Strongly Acidic Soil Detected",
                "message": (
                    f"Soil pH is {soil_ph:.2f}. Apply agricultural lime to restore 6.0-7.0 range "
                    "and prevent phosphorus lock-up."
                ),
            }
        )
    elif soil_ph > 7.8:
        alerts.append(
            {
                "severity": "warning",
                "title": "Alkaline Soil pH Alert",
                "message": (
                    f"Soil pH is {soil_ph:.2f}. Incorporate gypsum and organic compost to prevent "
                    "iron/zinc micronutrient deficiency."
                ),
            }
        )

    if temperature >= 35.0:
        alerts.append(
            {
                "severity": "warning",
                "title": "High Heat Evapotranspiration Stress",
                "message": (
                    f"Field temperature reached {temperature:.1f}°C ({et_risk} ET). "
                    "Schedule watering during dawn/dusk or use mulching."
                ),
            }
        )

    if step1.get("wind_speed_kmh", 0.0) >= 28.0:
        alerts.append(
            {
                "severity": "warning",
                "title": "Strong Wind Advisory",
                "message": (
                    f"Open-Meteo wind speed is {step1['wind_speed_kmh']:.1f} km/h. "
                    "Avoid spraying and check crop staking / polyhouse covers."
                ),
            }
        )

    if not alerts:
        alerts.append(
            {
                "severity": "info",
                "title": "Field Conditions Healthy",
                "message": (
                    f"Telemetry is balanced for {step2['primary_recommended_crop']} "
                    f"(pH {soil_ph:.2f}, moisture {soil_moisture:.1f}%, temp {temperature:.1f}°C)."
                ),
            }
        )

    reasoning_trace = [
        {
            "step_number": 1,
            "step_name": "Step 1: Field & Climate Assessment",
            "summary": step1["assessment_summary"],
            "details": [
                f"Live reading: Moisture {soil_moisture:.1f}%, Temp {temperature:.1f} C, "
                f"Humidity {float(sensor_data['humidity']):.1f}%, pH {soil_ph:.2f}.",
                f"SQLite trend across {step1['recent_readings_analyzed']} recent points: "
                f"{trend.upper()} ({step1['moisture_delta_pct']:+.1f}%).",
                f"Weather check: {rain_prob:.0f}% 24h rain probability ({rain_mm:.1f} mm expected), "
                f"evapotranspiration risk = {et_risk.upper()}.",
            ],
        },
        {
            "step_number": 2,
            "step_name": "Step 2: Crop Planning & Resource Estimation",
            "summary": (
                f"Top crop match: {step2['primary_recommended_crop']} "
                f"({step2['recommended_crops'][0]['suitability_score']}% suitability) for {step2['indian_season']}."
            ),
            "details": [
                f"Recommended window: {step2['recommended_crops'][0]['planting_window']}.",
                f"Estimated water budget: {step2['water_plan']['estimated_liters_per_acre_day']:,} L/acre/day.",
                f"NPK plan: {step2['npk_plan']['ratio_summary']}. {step2['npk_plan']['soil_amendment']}",
            ],
        },
        {
            "step_number": 3,
            "step_name": "Step 3: Autonomous Irrigation & Action Planner",
            "summary": f"Decision: Pump {'ON' if pump_command else 'OFF'} ({duration_sec}s) — {decision_reason}",
            "details": [
                decision_reason,
                water_saving_note,
                f"Generated {len(alerts)} farmer alert(s) for active monitoring.",
            ],
        },
    ]

    action_label = f"Pump ON for {duration_sec}s" if pump_command else "Pump OFF"
    ai_summary = (
        f"{action_label}. {decision_reason} "
        f"Best crop match: {step2['primary_recommended_crop']} ({step2['npk_plan']['ratio_summary']})."
    )

    return {
        "step3_irrigation_action": {
            "pump_command": pump_command,
            "duration_sec": duration_sec,
            "decision_reason": decision_reason,
            "water_saving_note": water_saving_note,
        },
        "critical_alerts": alerts,
        "reasoning_trace": reasoning_trace,
        "ai_summary": ai_summary,
    }


# ---------------------------------------------------------------------------
# LLM Agent Pipelines (OpenAI + Gemini) + Unified Orchestrator + Chatbot
# ---------------------------------------------------------------------------


def _build_agent_prompts(
    sensor_data: dict[str, Any],
    recent_history: list[dict[str, Any]],
    weather_data: dict[str, Any],
    baseline_step1: dict[str, Any],
) -> tuple[str, str]:
    """Build shared system instruction and user prompt for OpenAI/Gemini agents."""
    season_short, season_label = _get_indian_season()
    recent_moisture_series = [round(float(r["soil_moisture"]), 1) for r in recent_history[-8:]]

    system_instruction = (
        "You are AgriMind AI, an autonomous precision agriculture agent for Indian farming "
        "(especially Karnataka / Mandya Cauvery basin and pan-India Kharif/Rabi/Zaid systems). "
        "Execute a rigorous 3-step reasoning pipeline: "
        "Step 1 (Field & Climate Assessment), "
        "Step 2 (Crop Planning & Resource Estimation for Indian agriculture with planting windows, "
        "expected_yield, daily water in liters/acre/day, and NPK kg/ha + pH amendments), and "
        "Step 3 (Autonomous Irrigation & Action Planner). "
        "Never irrigate if 24h rain probability >= 60% or expected rain >= 5mm unless soil moisture < 20%. "
        "Never irrigate if soil moisture >= 60%. Trigger irrigation when soil moisture < 42% (or < 48% and falling "
        "in high evapotranspiration) with rain risk low, setting duration_sec between 120 and 900 seconds. "
        "If pump_command is False, duration_sec MUST be 0."
    )

    prompt = (
        f"Current Date/Season: {datetime.now().strftime('%Y-%m-%d')} | Indian Season: {season_label} ({season_short})\n"
        f"Latest ESP32 Sensor Telemetry: {sensor_data}\n"
        f"Recent SQLite Soil Moisture History (oldest->newest): {recent_moisture_series}\n"
        f"Deterministic Step 1 Pre-Computation: {baseline_step1}\n"
        f"Weather Data (24h Forecast): {weather_data}\n\n"
        "Produce the complete structured JSON decision following Steps 1, 2, and 3, "
        "including 3 to 4 recommended Indian crops, NPK plan, water plan, critical alerts, "
        "and a 3-item reasoning_trace (step_number 1, 2, 3)."
    )
    return system_instruction, prompt


def _apply_safety_guardrails(
    result: dict[str, Any],
    sensor_data: dict[str, Any],
    baseline_step1: dict[str, Any],
) -> dict[str, Any]:
    """Enforce deterministic irrigation safety limits on LLM outputs."""
    soil_moisture = float(sensor_data["soil_moisture"])
    action = result["step3_irrigation_action"]
    if soil_moisture >= 65.0:
        action["pump_command"] = False
        action["duration_sec"] = 0
    elif baseline_step1["rain_expected_soon"] and soil_moisture >= 20.0:
        action["pump_command"] = False
        action["duration_sec"] = 0

    if not action["pump_command"]:
        action["duration_sec"] = 0
    else:
        action["duration_sec"] = int(max(60, min(1200, int(action["duration_sec"]))))

    # Preserve exact measured Step 1 numerical metrics for consistency in UI
    for key in (
        "moisture_delta_pct",
        "moisture_trend",
        "recent_readings_analyzed",
        "rain_probability_24h",
        "expected_rain_mm_24h",
        "rain_expected_soon",
    ):
        if key in baseline_step1:
            result["step1_field_assessment"][key] = baseline_step1[key]

    return result


def _call_openai_chat(
    messages: list[dict[str, str]],
    *,
    json_mode: bool = False,
    temperature: float = 0.2,
    max_tokens: int = 1600,
) -> str:
    """Call OpenAI Chat Completions REST API using OPENAI_API_KEY from env."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not _is_valid_api_key(api_key):
        raise RuntimeError("OPENAI_API_KEY is not configured")

    model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"
    body: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}

    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=body,
        )
        resp.raise_for_status()
        payload = resp.json()

    choices = payload.get("choices") or []
    if not choices:
        raise RuntimeError("OpenAI returned empty choices")
    content = str((choices[0].get("message") or {}).get("content") or "").strip()
    if not content:
        raise RuntimeError("OpenAI returned empty message content")
    return content


def _run_openai_pipeline(
    sensor_data: dict[str, Any],
    recent_history: list[dict[str, Any]],
    weather_data: dict[str, Any],
    baseline_step1: dict[str, Any],
) -> dict[str, Any]:
    """Execute the 3-step Agentic AI reasoning pipeline via OpenAI structured JSON."""
    system_instruction, prompt = _build_agent_prompts(
        sensor_data=sensor_data,
        recent_history=recent_history,
        weather_data=weather_data,
        baseline_step1=baseline_step1,
    )
    schema_json = json.dumps(AgenticPipelineOutput.model_json_schema())
    raw_json = _call_openai_chat(
        messages=[
            {
                "role": "system",
                "content": (
                    f"{system_instruction}\n\n"
                    f"Return valid JSON strictly matching this JSON Schema:\n{schema_json}"
                ),
            },
            {"role": "user", "content": prompt},
        ],
        json_mode=True,
        temperature=0.2,
        max_tokens=1800,
    )
    parsed = AgenticPipelineOutput.model_validate_json(raw_json)
    return _apply_safety_guardrails(parsed.model_dump(), sensor_data, baseline_step1)


def _run_gemini_pipeline(
    sensor_data: dict[str, Any],
    recent_history: list[dict[str, Any]],
    weather_data: dict[str, Any],
    baseline_step1: dict[str, Any],
) -> dict[str, Any]:
    """Execute the 3-step Agentic AI reasoning pipeline via Google Gemini structured JSON."""
    if genai is None or types is None:
        raise RuntimeError("google-genai package is not installed")

    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not _is_valid_api_key(api_key):
        raise RuntimeError("GEMINI_API_KEY is not configured")

    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    system_instruction, prompt = _build_agent_prompts(
        sensor_data=sensor_data,
        recent_history=recent_history,
        weather_data=weather_data,
        baseline_step1=baseline_step1,
    )

    client = genai.Client(api_key=api_key)
    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=AgenticPipelineOutput,
            temperature=0.2,
        ),
    )

    parsed = getattr(response, "parsed", None)
    if parsed is None:
        if response.text:
            parsed = AgenticPipelineOutput.model_validate_json(response.text)
        else:
            raise RuntimeError("Gemini returned empty structured response")

    return _apply_safety_guardrails(parsed.model_dump(), sensor_data, baseline_step1)


def run_agent_pipeline(
    sensor_data: dict[str, Any],
    recent_history: list[dict[str, Any]],
    weather_data: dict[str, Any] | None = None,
    *,
    moisture_trigger: float = 42.0,
    moisture_target: float = 62.0,
    max_runtime_safety_sec: int = 900,
) -> dict[str, Any]:
    """Run the 3-step Agentic AI pipeline (OpenAI -> Gemini -> rule-based fallback)."""
    resolved_weather = weather_data or get_weather_forecast()

    # Step 1 deterministic telemetry + trend + climate computation always runs first
    step1 = step1_field_and_climate_assessment(
        sensor_data,
        recent_history,
        resolved_weather,
        moisture_trigger=moisture_trigger,
        moisture_target=moisture_target,
    )

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    fallback_notes: list[str] = []

    if _is_valid_api_key(openai_key):
        try:
            openai_result = _run_openai_pipeline(
                sensor_data=sensor_data,
                recent_history=recent_history,
                weather_data=resolved_weather,
                baseline_step1=step1,
            )
            openai_result["engine_mode"] = "openai"
            openai_result["fallback_reason"] = None
            openai_result["weather_snapshot"] = resolved_weather
            return openai_result
        except Exception as exc:
            logger.warning("OpenAI API call failed, attempting fallback: %s", exc)
            fallback_notes.append(f"OpenAI unavailable ({exc})")

    if _is_valid_api_key(gemini_key) and genai is not None:
        try:
            gemini_result = _run_gemini_pipeline(
                sensor_data=sensor_data,
                recent_history=recent_history,
                weather_data=resolved_weather,
                baseline_step1=step1,
            )
            gemini_result["engine_mode"] = "gemini"
            gemini_result["fallback_reason"] = "; ".join(fallback_notes) if fallback_notes else None
            gemini_result["weather_snapshot"] = resolved_weather
            return gemini_result
        except Exception as exc:
            logger.warning("Gemini API call failed, switching to rule-based fallback: %s", exc)
            fallback_notes.append(f"Gemini unavailable ({exc})")

    fallback_reason = (
        "; ".join(fallback_notes) + "; executed offline rule-based AI engine"
        if fallback_notes
        else "No cloud LLM API key configured; using intelligent offline rule-based AI engine"
    )

    # Intelligent Rule-Based Multi-Step Fallback (Steps 2 and 3)
    step2 = step2_crop_and_resource_planning(sensor_data, step1)
    step3_bundle = step3_autonomous_irrigation_planner(
        sensor_data,
        step1,
        step2,
        moisture_trigger=moisture_trigger,
        moisture_target=moisture_target,
        max_runtime_safety_sec=max_runtime_safety_sec,
    )

    return {
        "engine_mode": "rule_based",
        "fallback_reason": fallback_reason,
        "step1_field_assessment": step1,
        "step2_crop_plan": step2,
        "step3_irrigation_action": step3_bundle["step3_irrigation_action"],
        "critical_alerts": step3_bundle["critical_alerts"],
        "reasoning_trace": step3_bundle["reasoning_trace"],
        "ai_summary": step3_bundle["ai_summary"],
        "weather_snapshot": resolved_weather,
    }


# ---------------------------------------------------------------------------
# Multilingual Context-Aware Farmer Chatbot
# ---------------------------------------------------------------------------

_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "kn": "Kannada (ಕನ್ನಡ)",
    "hi": "Hindi (हिन्दी)",
    "ta": "Tamil (தமிழ்)",
    "te": "Telugu (తెలుగు)",
    "ml": "Malayalam (മലയാളം)",
}


def _format_dataset_match_note(
    match: dict[str, Any] | None,
    language: str,
) -> str:
    """Format a concise localized reference to the closest historical CSV match."""
    if not match:
        return ""
    crop_name = match["recommended_crop"]
    water_l = match["water_req_liters"]
    fert = match["fertilizer_plan"]
    npk_val = match["npk"]
    alert = match["system_alert"]
    notes = {
        "kn": f" ಡೇಟಾಸೆಟ್ ಹೋಲಿಕೆ ({match['timestamp']}): ಬೆಳೆ {crop_name}, ನೀರು {water_l} L, ಗೊಬ್ಬರ: {fert}, NPK {npk_val} ({alert}).",
        "hi": f" डेटासेट मिलान ({match['timestamp']}): फसल {crop_name}, पानी {water_l} L, खाद: {fert}, NPK {npk_val} ({alert})।",
        "ta": f" தரவுத்தொகுப்பு பொருத்தம் ({match['timestamp']}): பயிர் {crop_name}, நீர் {water_l} L, உரம்: {fert}, NPK {npk_val}.",
        "te": f" డేటాసెట్ సరిపోలిక ({match['timestamp']}): పంట {crop_name}, నీరు {water_l} L, ఎరువు: {fert}, NPK {npk_val}.",
        "ml": f" ഡാറ്റാസെറ്റ് സാമ്യം ({match['timestamp']}): വിള {crop_name}, വെള്ളം {water_l} L, വളം: {fert}, NPK {npk_val}.",
        "en": f" Closest 21-day CSV match ({match['timestamp']}): {crop_name}, {water_l} L water, {fert}, NPK {npk_val} — {alert}.",
    }
    return notes.get(language, notes["en"])


def _offline_chatbot_reply(
    message: str,
    language: str,
    context: dict[str, Any],
) -> str:
    """Deterministic multilingual fallback reply grounded in live telemetry & CSV dataset."""
    telemetry = context.get("latest_telemetry") or {}
    moisture = float(telemetry.get("soil_moisture", 34.0))
    temp = float(telemetry.get("temperature", 28.0))
    ph = float(telemetry.get("soil_ph", 6.5))
    rain_prob = float(context.get("rain_probability_24h", 20.0))
    rain_mm = float(context.get("expected_rain_mm_24h", 0.0))
    crop = context.get("recommended_crop", "Ragi (Finger Millet)")
    npk = context.get("npk_ratio", "50:40:25 kg/ha")
    water_l = context.get("water_liters_per_day", 6200)
    pump_on = bool(context.get("pump_on", False))

    ds = context.get("dataset_knowledge") or {}
    ds_avg = ds.get("averages") or {}
    ds_matches = ds.get("nearest_historical_matches") or []
    top_match = ds_matches[0] if ds_matches else None
    mentioned_crop = ds.get("mentioned_crop")
    crop_profiles = ds.get("crop_profiles") or {}

    q = message.lower()

    # 1. Crop-specific dataset profile question (Rice, Sugarcane, Cotton, Maize, Ragi, Groundnut)
    if mentioned_crop and mentioned_crop in crop_profiles:
        prof = crop_profiles[mentioned_crop]
        trig = prof["trigger_below_moisture_pct"]
        excess = prof["excess_above_moisture_pct"]
        w_avg = prof["avg_water_liters"]
        w_min, w_max = prof["water_range_liters"]
        c_npk = prof["avg_npk"]
        match_note = _format_dataset_match_note(top_match, language)
        templates = {
            "kn": (
                f"{mentioned_crop} (ಡೇಟಾಸೆಟ್ {prof['record_count']} ದಾಖಲೆಗಳು): ಮಣ್ಣಿನ ತೇವಾಂಶ {trig}% ಕ್ಕಿಂತ ಕಡಿಮೆಯಾದಾಗ ಪಂಪ್ ಆನ್ ಆಗುತ್ತದೆ, {excess}% ಮೇಲ್ಪಟ್ಟರೆ ಅಧಿಕ ತೇವಾಂಶ ಎಚ್ಚರಿಕೆ. "
                f"ಸರಾಸರಿ ನೀರು {w_avg} L/ಚಕ್ರ ({w_min}-{w_max} L), ಸರಾಸರಿ NPK {c_npk['n']}:{c_npk['p']}:{c_npk['k']}.{match_note}"
            ),
            "hi": (
                f"{mentioned_crop} (डेटासेट {prof['record_count']} रिकॉर्ड): नमी {trig}% से कम होने पर पंप चालू होता है, {excess}% से ऊपर अधिक नमी चेतावनी। "
                f"औसत पानी {w_avg} L/चक्र ({w_min}-{w_max} L), औसत NPK {c_npk['n']}:{c_npk['p']}:{c_npk['k']}।{match_note}"
            ),
            "ta": (
                f"{mentioned_crop} ({prof['record_count']} தரவுகள்): ஈரப்பதம் {trig}% கீழ் பம்ப் ON, {excess}% மேல் அதிக ஈர எச்சரிக்கை. "
                f"சராசரி நீர் {w_avg} L ({w_min}-{w_max} L), சராசரி NPK {c_npk['n']}:{c_npk['p']}:{c_npk['k']}.{match_note}"
            ),
            "te": (
                f"{mentioned_crop} ({prof['record_count']} రికార్డులు): తేమ {trig}% కంటే తక్కువైతే పంపు ON, {excess}% పైన అధిక తేమ హెచ్చరిక. "
                f"సగటు నీరు {w_avg} L ({w_min}-{w_max} L), సగటు NPK {c_npk['n']}:{c_npk['p']}:{c_npk['k']}.{match_note}"
            ),
            "ml": (
                f"{mentioned_crop} ({prof['record_count']} ഡാറ്റകൾ): ഈർപ്പം {trig}% താഴെയാണെങ്കിൽ പമ്പ് ON, {excess}% മുകളിൽ അധിക ഈർപ്പ മുന്നറിയിപ്പ്. "
                f"ശരാശരി വെള്ളം {w_avg} L ({w_min}-{w_max} L), ശരാശരി NPK {c_npk['n']}:{c_npk['p']}:{c_npk['k']}.{match_note}"
            ),
            "en": (
                f"{mentioned_crop} (CSV profile, {prof['record_count']} records): Irrigates below {trig}% moisture; excess-moisture pump-OFF above {excess}%. "
                f"Average cycle water: {w_avg} L (range {w_min}-{w_max} L); mean N:P:K {c_npk['n']}:{c_npk['p']}:{c_npk['k']}.{match_note}"
            ),
        }
        return templates.get(language, templates["en"])

    # 2. 21-day CSV dataset summary / records / statistics query
    if any(
        k in q
        for k in (
            "dataset",
            "data",
            "history",
            "record",
            "records",
            "stat",
            "summary",
            "june",
            "average",
            "ಡೇಟಾ",
            "ಇತಿಹಾಸ",
            "डेटा",
            "इतिहास",
            "தரவு",
            "డేటా",
            "ഡാറ്റ",
        )
    ) and ds.get("loaded"):
        total = ds["total_records"]
        pump_cnt = ds["pump_on_events"]
        rain_cnt = ds["rain_deferrals"]
        excess_cnt = (ds.get("alert_counts") or {}).get("Excess Moisture Warning - Pump OFF", 0)
        templates = {
            "kn": (
                f"ಚಾಟ್‌ಬಾಟ್ ಡೇಟಾಸೆಟ್ ({ds['date_range']['start'][:10]} ರಿಂದ {ds['date_range']['end'][:10]}): ಒಟ್ಟು {total} ದಾಖಲೆಗಳು. "
                f"ಪಂಪ್ ON: {pump_cnt} ಬಾರಿ, ಮಳೆಯಿಂದ ನೀರು ಉಳಿತಾಯ: {rain_cnt} ಬಾರಿ, ಅಧಿಕ ತೇವಾಂಶ ಎಚ್ಚರಿಕೆ: {excess_cnt}. "
                f"ಸರಾಸರಿ ತೇವಾಂಶ {ds_avg.get('soil_moisture_pct')}% | pH {ds_avg.get('soil_ph')} | NPK {ds_avg.get('nitrogen_n')}:{ds_avg.get('phosphorus_p')}:{ds_avg.get('potassium_k')}."
            ),
            "hi": (
                f"कृषि डेटासेट ({ds['date_range']['start'][:10]} से {ds['date_range']['end'][:10]}): कुल {total} रिकॉर्ड। "
                f"पंप चालू: {pump_cnt} बार, बारिश से सिंचाई टली (पानी बचा): {rain_cnt} बार, अधिक नमी चेतावनी: {excess_cnt}। "
                f"औसत नमी {ds_avg.get('soil_moisture_pct')}% | pH {ds_avg.get('soil_ph')} | NPK {ds_avg.get('nitrogen_n')}:{ds_avg.get('phosphorus_p')}:{ds_avg.get('potassium_k')}।"
            ),
            "ta": (
                f"21-நாள் தரவுத்தொகுப்பு: மொத்தம் {total} பதிவுகள். பம்ப் ON: {pump_cnt}, மழை நீர் சேமிப்பு: {rain_cnt}, அதிக ஈர எச்சரிக்கை: {excess_cnt}. "
                f"சராசரி ஈரப்பதம் {ds_avg.get('soil_moisture_pct')}% | pH {ds_avg.get('soil_ph')} | NPK {ds_avg.get('nitrogen_n')}:{ds_avg.get('phosphorus_p')}:{ds_avg.get('potassium_k')}."
            ),
            "te": (
                f"21-రోజుల డేటాసెట్: మొత్తం {total} రికార్డులు. పంపు ON: {pump_cnt}, వర్షంతో నీటి ఆదా: {rain_cnt}, అధిక తేమ: {excess_cnt}. "
                f"సగటు తేమ {ds_avg.get('soil_moisture_pct')}% | pH {ds_avg.get('soil_ph')} | NPK {ds_avg.get('nitrogen_n')}:{ds_avg.get('phosphorus_p')}:{ds_avg.get('potassium_k')}."
            ),
            "ml": (
                f"21-ദിവസത്തെ ഡാറ്റാസെറ്റ്: ആകെ {total} റെക്കോർഡുകൾ. പമ്പ് ON: {pump_cnt}, മഴ മൂലം ലാഭിച്ച ജലസേചനം: {rain_cnt}, അധിക ഈർപ്പം: {excess_cnt}. "
                f"ശരാശരി ഈർപ്പം {ds_avg.get('soil_moisture_pct')}% | pH {ds_avg.get('soil_ph')} | NPK {ds_avg.get('nitrogen_n')}:{ds_avg.get('phosphorus_p')}:{ds_avg.get('potassium_k')}."
            ),
            "en": (
                f"Loaded CSV dataset ({ds['date_range']['start'][:10]} to {ds['date_range']['end'][:10]}): {total:,} half-hourly field records. "
                f"Includes {pump_cnt} Pump-ON cycles, {rain_cnt} Rain-Deferred water savings, and {excess_cnt} Excess-Moisture Pump-OFF warnings; "
                f"mean Moisture {ds_avg.get('soil_moisture_pct')}%, pH {ds_avg.get('soil_ph')}, N:P:K {ds_avg.get('nitrogen_n')}:{ds_avg.get('phosphorus_p')}:{ds_avg.get('potassium_k')}."
            ),
        }
        return templates.get(language, templates["en"])

    # 3. Fertilizer / NPK / pH advisory (grounded in dataset rules: pH < 5.8 Lime, N < 45 Urea, P < 25 / K < 30 NPK 19:19:19)
    if any(
        k in q
        for k in (
            "fert",
            "npk",
            "urea",
            "lime",
            "nitrogen",
            "phosphorus",
            "potassium",
            "ph",
            "ಗೊಬ್ಬರ",
            "खाद",
            "उर्वरक",
            "உரம்",
            "ఎరువు",
            "വളം",
        )
    ):
        ph_action_en = (
            "pH < 5.8 requires Agricultural Lime (pH Correction)"
            if ph < 5.8
            else "pH is within neutral range (5.8-8.0), so Lime is not needed"
        )
        match_note = _format_dataset_match_note(top_match, language)
        templates = {
            "kn": (
                f"ಪ್ರಸ್ತುತ ಮಣ್ಣಿನ pH ({ph:.1f}) ಮತ್ತು ಡೇಟಾಸೆಟ್ ನಿಯಮ: pH < 5.8 ಆದರೆ ಕೃಷಿ ಸುಣ್ಣ (Lime), N < 45 ಆದರೆ ಯೂರಿಯಾ, P < 25 ಅಥವಾ K < 30 ಆದರೆ NPK 19:19:19 ಬಳಸಿ. "
                f"ನಿರ್ದೇಶಿತ ಬೆಳೆ '{crop}', NPK: {npk}.{match_note}"
            ),
            "hi": (
                f"वर्तमान मिट्टी pH ({ph:.1f}) और डेटासेट नियम: pH < 5.8 पर कृषि चूना (Lime), N < 45 पर यूरिया, और P < 25 या K < 30 पर संतुलित NPK 19:19:19 दें। "
                f"सुझाई फसल: '{crop}', NPK: {npk}।{match_note}"
            ),
            "ta": (
                f"தற்போதைய மண் pH ({ph:.1f}): pH < 5.8 எனில் சுண்ணாம்பு (Lime), N < 45 எனில் யூரியா, P < 25 அல்லது K < 30 எனில் NPK 19:19:19 இடவும். "
                f"பரிந்துரைக்கப்பட்ட பயிர் '{crop}', NPK: {npk}.{match_note}"
            ),
            "te": (
                f"ప్రస్తుత నేల pH ({ph:.1f}): pH < 5.8 అయితే సున్నం (Lime), N < 45 అయితే యూరియా, P < 25 లేదా K < 30 అయితే NPK 19:19:19 వాడండి. "
                f"సూచించిన పంట '{crop}', NPK: {npk}.{match_note}"
            ),
            "ml": (
                f"നിലവിലെ മണ്ണിന്റെ pH ({ph:.1f}): pH < 5.8 ആണെങ്കിൽ കുമ്മായം (Lime), N < 45 എങ്കിൽ യൂറിയ, P < 25 അല്ലെങ്കിൽ K < 30 എങ്കിൽ NPK 19:19:19 ഉപയോഗിക്കുക. "
                f"നിർദ്ദേശിച്ച വിള '{crop}', NPK: {npk}.{match_note}"
            ),
            "en": (
                f"At soil pH {ph:.1f}, {ph_action_en}. Dataset NPK rules: N < 45 mg/kg -> Urea / Nitrogen Supplement; P < 25 or K < 30 -> Balanced NPK 19:19:19 (recommended crop: {crop}, NPK {npk}).{match_note}"
            ),
        }
        return templates.get(language, templates["en"])

    # 4. Crop recommendation query
    if any(k in q for k in ("crop", "grow", "plant", "ಬೆಳೆ", "फसल", "பயிர்", "పంట", "വിള")):
        match_note = _format_dataset_match_note(top_match, language)
        templates = {
            "kn": f"ಮಣ್ಣಿನ pH ({ph:.1f}) ಮತ್ತು ತೇವಾಂಶ ({moisture:.1f}%) ಪ್ರಕಾರ '{crop}' ಬೆಳೆಯುವುದು ಉತ್ತಮ. NPK ಪ್ರಮಾಣ: {npk}, ದೈನಂದಿನ ನೀರು: {water_l} L/acre.{match_note}",
            "hi": f"मिट्टी के pH ({ph:.1f}) और नमी ({moisture:.1f}%) के अनुसार '{crop}' सबसे उपयुक्त है। NPK अनुपात: {npk}, पानी: {water_l} L/एकड़/दिन।{match_note}",
            "ta": f"மண் pH ({ph:.1f}) மற்றும் ஈரப்பதம் ({moisture:.1f}%) அடிப்படையில் '{crop}' சிறந்தது. NPK: {npk}, தினசரி நீர்: {water_l} L/ஏக்கர்.{match_note}",
            "te": f"నేల pH ({ph:.1f}) మరియు తేమ ({moisture:.1f}%) ప్రకారం '{crop}' అనుకూలం. NPK: {npk}, రోజువారీ నీరు: {water_l} L/ఎకరం.{match_note}",
            "ml": f"മണ്ണിന്റെ pH ({ph:.1f}), ഈർപ്പം ({moisture:.1f}%) എന്നിവ അനുസരിച്ച് '{crop}' അനുയോജ്യമാണ്. NPK: {npk}, വെള്ളം: {water_l} L/ഏക്കർ.{match_note}",
            "en": f"For soil pH {ph:.1f} and {moisture:.1f}% moisture, {crop} is the top match (NPK: {npk}, water budget: {water_l:,} L/acre/day).{match_note}",
        }
        return templates.get(language, templates["en"])

    # 5. Rain & weather forecast query
    if any(k in q for k in ("rain", "weather", "ಮಳೆ", "ಹವಾಮಾನ", "बारिश", "मौसम", "மழை", "వర్షం", "മഴ")):
        rain_defer_cnt = ds.get("rain_deferrals", 43)
        templates = {
            "kn": f"ಮುಂದಿನ 24 ಗಂಟೆಗಳಲ್ಲಿ ಮಳೆ ಸಾಧ್ಯತೆ {rain_prob:.0f}% ({rain_mm:.1f} mm), ತಾಪಮಾನ {temp:.1f}°C. ಡೇಟಾಸೆಟ್ ಪ್ರಕಾರ 8+ mm ಮಳೆ ನಿರೀಕ್ಷೆಯಲ್ಲಿ ({rain_defer_cnt} ಬಾರಿ) ಪಂಪ್ ತಡೆದು ನೀರು ಉಳಿಸಲಾಗಿದೆ.",
            "hi": f"अगले 24 घंटों में बारिश की संभावना {rain_prob:.0f}% ({rain_mm:.1f} mm), तापमान {temp:.1f}°C है। डेटासेट में >=8 mm बारिश पूर्वानुमान पर {rain_defer_cnt} बार सिंचाई रोककर पानी बचाया गया।",
            "ta": f"அடுத்த 24 மணி நேரத்தில் மழை வாய்ப்பு {rain_prob:.0f}% ({rain_mm:.1f} mm), வெப்பம் {temp:.1f}°C. 8+ mm மழை முன்னறிவிப்பில் {rain_defer_cnt} முறை பாசனம் நிறுத்தி நீர் சேமிக்கப்பட்டது.",
            "te": f"రాబోయే 24 గంటల్లో వర్షం అవకాశం {rain_prob:.0f}% ({rain_mm:.1f} mm), ఉష్ణోగ్రత {temp:.1f}°C. 8+ mm వర్షం ఉన్నప్పుడు {rain_defer_cnt} సార్లు నీరు ఆదా చేయబడింది.",
            "ml": f"അടുത്ത 24 മണിക്കൂറിൽ മഴ സാധ്യത {rain_prob:.0f}% ({rain_mm:.1f} mm), താപനില {temp:.1f}°C. 8+ mm മഴ പ്രവചനത്തിൽ {rain_defer_cnt} തവണ ജലസേചനം മാറ്റിവച്ച് വെള്ളം ലാഭിച്ചു.",
            "en": f"24h Mandya rain probability is {rain_prob:.0f}% ({rain_mm:.1f} mm expected) at {temp:.1f}°C. Per dataset rules (>=8.0 mm rain defers irrigation, {rain_defer_cnt} historical water-saving events), {'rain-delay holds irrigation.' if rain_prob >= 60 or rain_mm >= 8.0 else 'rain risk is low.'}",
        }
        return templates.get(language, templates["en"])

    # Default water/pump/status summary + closest historical dataset match
    advice_en = (
        "Pump is currently ON supplying water."
        if pump_on
        else ("Rain is expected soon, so holding irrigation saves water."
              if rain_prob >= 60 or rain_mm >= 8.0
              else ("Soil moisture is low (<42%); watering is recommended."
                    if moisture < 42
                    else "Soil moisture is optimal; no watering needed right now."))
    )
    match_note = _format_dataset_match_note(top_match, language)
    templates = {
        "kn": f"ಪ್ರಸ್ತುತ ತೇವಾಂಶ {moisture:.1f}%, ತಾಪಮಾನ {temp:.1f}°C, pH {ph:.1f}, ಮಳೆ ಸಾಧ್ಯತೆ {rain_prob:.0f}%. {'ಪಂಪ್ ಚಾಲನೆಯಲ್ಲಿದೆ.' if pump_on else ('ಮಳೆ ನಿರೀಕ್ಷೆಯಿರುವುದರಿಂದ ನೀರಾವರಿ ಬೇಡ.' if rain_prob >= 60 or rain_mm >= 8.0 else ('ತೇವಾಂಶ ಕಡಿಮೆಯಿದೆ, ನೀರು ಹಾಯಿಸಿ.' if moisture < 42 else 'ತೇವಾಂಶ ಉತ್ತಮವಾಗಿದೆ, ಪಂಪ್ ಆಫ್ ಇದೆ.'))}{match_note}",
        "hi": f"वर्तमान नमी {moisture:.1f}%, तापमान {temp:.1f}°C, pH {ph:.1f}, बारिश संभावना {rain_prob:.0f}%। {'पंप अभी चालू है।' if pump_on else ('बारिश की उम्मीद है, सिंचाई रोकी गई है।' if rain_prob >= 60 or rain_mm >= 8.0 else ('नमी कम है, सिंचाई की सलाह है।' if moisture < 42 else 'नमी उत्तम है, अभी पानी की जरूरत नहीं।'))}{match_note}",
        "ta": f"தற்போதைய ஈரப்பதம் {moisture:.1f}%, வெப்பம் {temp:.1f}°C, pH {ph:.1f}, மழை {rain_prob:.0f}%. {'பம்ப் இயங்குகிறது.' if pump_on else ('ஈரப்பதம் குறைவு, பாசனம் தேவை.' if moisture < 42 and rain_prob < 60 else 'தற்போது பாசனம் தேவையில்லை.')}{match_note}",
        "te": f"ప్రస్తుత తేమ {moisture:.1f}%, ఉష్ణోగ్రత {temp:.1f}°C, pH {ph:.1f}, వర్షం {rain_prob:.0f}%. {'పంపు నడుస్తోంది.' if pump_on else ('తేమ తక్కువ, నీరు పెట్టండి.' if moisture < 42 and rain_prob < 60 else 'ప్రస్తుతం నీరు అవసరం లేదు.')}{match_note}",
        "ml": f"നിലവിലെ ഈർപ്പം {moisture:.1f}%, താപനില {temp:.1f}°C, pH {ph:.1f}, മഴ {rain_prob:.0f}%. {'പമ്പ് ഓൺ ആണ്.' if pump_on else ('ഈർപ്പം കുറവാണ്, നനയ്ക്കുക.' if moisture < 42 and rain_prob < 60 else 'ഇപ്പോൾ നനയ്ക്കേണ്ടതില്ല.')}{match_note}",
        "en": f"Live field status: Moisture {moisture:.1f}%, Temp {temp:.1f}°C, pH {ph:.1f}, 24h Rain {rain_prob:.0f}%. {advice_en}{match_note}",
    }
    return templates.get(language, templates["en"])


def run_farmer_chatbot(
    message: str,
    language: str,
    history: list[dict[str, str]],
    field_context: dict[str, Any],
) -> dict[str, Any]:
    """Answer farmer questions using OpenAI with live telemetry + 1000-row CSV knowledge."""
    lang_code = language if language in _LANGUAGE_NAMES else "en"
    lang_name = _LANGUAGE_NAMES[lang_code]
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if _is_valid_api_key(openai_key):
        try:
            system_msg = (
                "You are AgriMind Sahayak, a helpful AI agronomist assistant for Indian farmers "
                "(Mandya, Karnataka & pan-India crops). "
                f"ALWAYS reply strictly in {lang_name}. "
                "Keep replies practical, warm, accurate, and concise (2-5 short sentences or bullet points). "
                "Use BOTH the live ESP32 field telemetry and the included 'dataset_knowledge' "
                "(1,000 half-hourly agronomic records from 2026-06-01 to 2026-06-21 covering crop "
                "thresholds, Water_Req_Liters, N-P-K / pH fertilizer plans, rainfall deferrals, and "
                "nearest_historical_matches) when answering. Never fabricate sensor numbers.\n\n"
                f"LIVE FIELD & DATASET CONTEXT:\n{json.dumps(field_context, ensure_ascii=False)}"
            )
            messages: list[dict[str, str]] = [{"role": "system", "content": system_msg}]
            for item in history[-6:]:
                role = item.get("role")
                content = str(item.get("content") or "").strip()
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content})
            messages.append({"role": "user", "content": message})

            reply = _call_openai_chat(
                messages=messages,
                json_mode=False,
                temperature=0.35,
                max_tokens=450,
            )
            return {
                "status": "ok",
                "reply": reply,
                "engine_mode": "openai",
                "language": lang_code,
            }
        except Exception as exc:
            logger.warning("OpenAI chatbot call failed, falling back offline: %s", exc)

    return {
        "status": "ok",
        "reply": _offline_chatbot_reply(message, lang_code, field_context),
        "engine_mode": "rule_based",
        "language": lang_code,
    }
