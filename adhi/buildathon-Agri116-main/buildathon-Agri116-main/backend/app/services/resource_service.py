"""
Resource Optimization & Reports Service:
- Analyzes water consumption, pump duration, irrigation frequency, and water efficiency estimates.
- Provides crop-stage & soil pH fertilizer/NPK guidance while explicitly noting when NPK sensors are unavailable.
- Generates combined operational reports and downloadable CSV exports.
"""
import csv
import io
from datetime import datetime, timezone
from typing import Any, Dict, List

from app.core.firebase_client import rtdb
from app.data.crop_catalog import VEGETABLE_CATALOG
from app.services.alert_service import list_alerts
from app.services.irrigation_service import FLOW_RATE_LITERS_PER_MIN, list_irrigation_history
from app.services.sensor_service import get_esp32_connection_status, get_farm_profile, get_latest_sensor, get_sensor_history


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_resource_optimization(farm_id: str = "farm-mandya-01") -> Dict[str, Any]:
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    history = list_irrigation_history(farm_id, limit=60)
    conn = get_esp32_connection_status(farm, latest)

    completed = [h for h in history if h.action == "on" and h.status != "blocked"]
    total_liters = round(sum(h.estimated_water_liters for h in completed), 1)
    total_minutes = round(sum(h.duration_minutes for h in completed), 1)
    auto_runs = sum(1 for h in completed if h.mode == "Auto")
    manual_runs = sum(1 for h in completed if h.mode == "Manual")
    avg_run_liters = round(total_liters / len(completed), 1) if completed else 0.0

    area_ha = farm.areaHectares
    crop_spec = VEGETABLE_CATALOG.get(farm.currentCrop, VEGETABLE_CATALOG["Tomato"])
    cycle_liters_est = round(crop_spec["water_liters_per_ha_cycle"] * area_ha, 0)
    baseline_naive_liters = round(max(total_liters * 1.24, area_ha * 8500.0 if completed else 0.0), 1)
    estimated_water_saved_liters = round(max(0.0, baseline_naive_liters - total_liters), 1)

    soil_m = latest.soil_moisture if latest else None
    soil_ph = latest.soil_ph if latest else None
    temp = latest.temperature if latest else None

    npk_measured = bool(
        latest and latest.nitrogen is not None and latest.phosphorus is not None and latest.potassium is not None
    )

    n_lo, n_hi = crop_spec["N"]
    p_lo, p_hi = crop_spec["P"]
    k_lo, k_hi = crop_spec["K"]
    ph_lo, ph_hi = crop_spec["ph"]

    if npk_measured:
        plan_note = "Fertilizer schedule reflects measured field NPK values."
    elif soil_ph is not None:
        plan_note = (
            f"No physical NPK probe is connected to ESP32; values below are agronomic crop reference targets for "
            f"{farm.currentCrop} adjusted by your measured soil pH ({soil_ph:.2f})."
        )
    else:
        plan_note = f"No physical NPK probe connected; reference targets shown for {farm.currentCrop}."

    fertilizer_plan: Dict[str, Any] = {
        "crop": farm.currentCrop,
        "npk_sensor_measured": npk_measured,
        "data_status": "measured" if npk_measured else "sensor_unavailable_regional_reference",
        "measured_npk": (
            {"N": latest.nitrogen, "P": latest.phosphorus, "K": latest.potassium}
            if npk_measured and latest
            else None
        ),
        "target_soil_ranges_kg_per_ha": {
            "nitrogen_range": f"{n_lo}-{n_hi} kg/ha equivalent",
            "phosphorus_range": f"{p_lo}-{p_hi} kg/ha equivalent",
            "potassium_range": f"{k_lo}-{k_hi} kg/ha equivalent",
            "optimal_ph_range": f"{ph_lo:.1f}-{ph_hi:.1f}",
        },
        "note": plan_note,
        "dosage_recommendations": [],
    }

    if npk_measured and latest:
        n_mid = (n_lo + n_hi) / 2.0
        p_mid = (p_lo + p_hi) / 2.0
        k_mid = (k_lo + k_hi) / 2.0
        fertilizer_plan["dosage_recommendations"] = [
            {
                "nutrient": "Nitrogen (Urea / Split Fertigation)",
                "status": "deficit" if (latest.nitrogen or 0) < n_lo else ("optimal" if (latest.nitrogen or 0) <= n_hi else "excess"),
                "guidance": f"Measured {latest.nitrogen} vs target {n_lo}-{n_hi} (midpoint {n_mid:.0f}). Split into 3 doses after germination.",
            },
            {
                "nutrient": "Phosphorus (DAP / SSP Basal)",
                "status": "deficit" if (latest.phosphorus or 0) < p_lo else ("optimal" if (latest.phosphorus or 0) <= p_hi else "excess"),
                "guidance": f"Measured {latest.phosphorus} vs target {p_lo}-{p_hi} (midpoint {p_mid:.0f}). Incorporate near root zone before transplanting.",
            },
            {
                "nutrient": "Potassium (MOP / SOP Fruiting)",
                "status": "deficit" if (latest.potassium or 0) < k_lo else ("optimal" if (latest.potassium or 0) <= k_hi else "excess"),
                "guidance": f"Measured {latest.potassium} vs target {k_lo}-{k_hi} (midpoint {k_mid:.0f}). Supports fruit weight and drought tolerance.",
            },
        ]
    else:
        fertilizer_plan["dosage_recommendations"] = [
            {
                "nutrient": "Nitrogen (Basal + Split Top-Dressing)",
                "status": "reference_estimate",
                "guidance": f"Target zone {n_lo}-{n_hi}. Avoid over-application before heavy rainfall or high soil moisture to prevent leaching.",
            },
            {
                "nutrient": "Phosphorus (Root Establishment)",
                "status": "reference_estimate",
                "guidance": f"Target zone {p_lo}-{p_hi}. Apply as basal dose alongside compost; bioavailability drops below pH 5.8.",
            },
            {
                "nutrient": "Potassium (Flowering & Fruiting)",
                "status": "reference_estimate",
                "guidance": f"Target zone {k_lo}-{k_hi}. Prioritise during flowering/fruit fill stages for better market grade.",
            },
        ]

    tips: List[Dict[str, str]] = []
    if soil_m is not None:
        if soil_m >= farm.moistureTarget:
            tips.append(
                {
                    "category": "Water Conservation",
                    "priority": "high",
                    "tip": f"Soil moisture ({soil_m:.1f}%) meets/exceeds target ({farm.moistureTarget:.1f}%). Keep pump OFF to save ~{int(FLOW_RATE_LITERS_PER_MIN * 15)}L/cycle and avoid nutrient runoff.",
                }
            )
        elif soil_m < farm.moistureMinThreshold:
            tips.append(
                {
                    "category": "Precision Irrigation",
                    "priority": "high",
                    "tip": f"Moisture ({soil_m:.1f}%) dropped below {farm.moistureMinThreshold:.1f}%. Irrigate in pulse cycles until {farm.moistureTarget:.1f}% rather than continuous flooding.",
                }
            )
        else:
            tips.append(
                {
                    "category": "Optimal Moisture Window",
                    "priority": "medium",
                    "tip": f"Moisture ({soil_m:.1f}%) is inside safe band [{farm.moistureMinThreshold:.1f}%, {farm.moistureTarget:.1f}%]. Early morning irrigation (06:00-08:30) reduces evaporation by ~18%.",
                }
            )

    if soil_ph is not None:
        if soil_ph < ph_lo:
            tips.append(
                {
                    "category": "Soil pH Correction",
                    "priority": "high",
                    "tip": f"Acidic soil pH ({soil_ph:.2f}) is below {farm.currentCrop} minimum ({ph_lo:.1f}). Apply agricultural lime or dolomite to unlock phosphorus & calcium uptake before adding extra NPK.",
                }
            )
        elif soil_ph > ph_hi:
            tips.append(
                {
                    "category": "Soil pH Correction",
                    "priority": "high",
                    "tip": f"Alkaline soil pH ({soil_ph:.2f}) exceeds {ph_hi:.1f}. Add gypsum + organic compost/vermicompost to improve micronutrient solubility.",
                }
            )
        else:
            tips.append(
                {
                    "category": "Nutrient Efficiency",
                    "priority": "low",
                    "tip": f"Soil pH ({soil_ph:.2f}) is optimal for {farm.currentCrop}, maximizing fertilizer uptake without corrective amendments.",
                }
            )

    if temp is not None and temp > farm.tempMaxThreshold - 2.0:
        tips.append(
            {
                "category": "Mulching & Evapotranspiration",
                "priority": "medium",
                "tip": f"Warm field temp ({temp:.1f}°C) increases root-zone evaporation. Organic straw mulch cuts irrigation frequency by ~15-20%.",
            }
        )

    return {
        "farm_id": farm_id,
        "crop": farm.currentCrop,
        "area_hectares": area_ha,
        "water_availability": farm.waterAvailability,
        "telemetry_mode": "simulated" if (latest and latest.data_type == "simulated") else ("measured" if latest else "unavailable"),
        "connection": conn,
        "water_metrics": {
            "total_irrigation_runs": len(completed),
            "auto_runs": auto_runs,
            "manual_runs": manual_runs,
            "total_water_liters": total_liters,
            "total_pump_runtime_minutes": total_minutes,
            "avg_water_per_run_liters": avg_run_liters,
            "estimated_cycle_water_requirement_liters": cycle_liters_est,
            "estimated_water_saved_liters": estimated_water_saved_liters,
            "pump_flow_rate_lpm": FLOW_RATE_LITERS_PER_MIN,
            "note": "Water liters are calculated from logged pump runtime x calibrated 35 L/min pump flow rate.",
        },
        "fertilizer_plan": fertilizer_plan,
        "savings_tips": tips,
        "generated_at": _now_iso(),
    }


def get_reports_summary(farm_id: str = "farm-mandya-01") -> Dict[str, Any]:
    sensor_hist = get_sensor_history(farm_id, limit=60)
    irrigation_hist = list_irrigation_history(farm_id, limit=50)
    alerts = list_alerts(farm_id, include_acknowledged=True)
    raw_decisions = rtdb.get(f"ai_decisions/{farm_id}") or {}
    decisions: List[Dict[str, Any]] = []
    if isinstance(raw_decisions, dict):
        for k, v in raw_decisions.items():
            if isinstance(v, dict):
                v.setdefault("id", k)
                decisions.append(v)
    decisions.sort(key=lambda d: d.get("created_at", ""), reverse=True)

    avg_m = round(sum(r.soil_moisture for r in sensor_hist) / len(sensor_hist), 2) if sensor_hist else None
    avg_t = round(sum(r.temperature for r in sensor_hist) / len(sensor_hist), 2) if sensor_hist else None
    avg_h = round(sum(r.humidity for r in sensor_hist) / len(sensor_hist), 2) if sensor_hist else None
    avg_ph = round(sum(r.soil_ph for r in sensor_hist) / len(sensor_hist), 2) if sensor_hist else None

    return {
        "farm_id": farm_id,
        "telemetry_summary": {
            "sample_count": len(sensor_hist),
            "avg_soil_moisture": avg_m,
            "avg_temperature": avg_t,
            "avg_humidity": avg_h,
            "avg_soil_ph": avg_ph,
            "records": [r.model_dump() for r in reversed(sensor_hist[-25:])],
        },
        "irrigation_summary": {
            "total_events": len(irrigation_hist),
            "total_liters": round(sum(e.estimated_water_liters for e in irrigation_hist), 1),
            "records": [e.model_dump() for e in irrigation_hist[:25]],
        },
        "ai_decisions": decisions[:25],
        "alerts_summary": {
            "total": len(alerts),
            "unacknowledged": sum(1 for a in alerts if not a.is_acknowledged),
            "records": [a.model_dump() for a in alerts[:25]],
        },
        "generated_at": _now_iso(),
    }


def export_reports_csv(farm_id: str = "farm-mandya-01", kind: str = "sensors") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)

    if kind == "irrigation":
        writer.writerow([
            "id", "started_at", "ended_at", "mode", "trigger_source", "action",
            "pump_type", "safety_authorized", "duration_minutes", "estimated_water_liters",
            "moisture_before", "moisture_after", "status", "notes",
        ])
        for row in list_irrigation_history(farm_id, limit=200):
            writer.writerow([
                row.id, row.started_at, row.ended_at or "", row.mode, row.trigger_source,
                row.action, row.pump_type, row.safety_authorized, row.duration_minutes,
                row.estimated_water_liters, row.moisture_before, row.moisture_after or "",
                row.status, row.notes,
            ])
    elif kind == "alerts":
        writer.writerow([
            "id", "created_at", "severity", "alert_type", "title", "metric_name",
            "metric_value", "threshold_value", "is_acknowledged", "acknowledged_at", "message",
        ])
        for row in list_alerts(farm_id, include_acknowledged=True):
            writer.writerow([
                row.id, row.created_at, row.severity, row.alert_type, row.title,
                row.metric_name, row.metric_value, row.threshold_value,
                row.is_acknowledged, row.acknowledged_at or "", row.message,
            ])
    else:
        writer.writerow([
            "id", "recorded_at", "device_id", "source", "data_type",
            "soil_moisture", "temperature", "humidity", "soil_ph",
            "nitrogen", "phosphorus", "potassium",
        ])
        for row in get_sensor_history(farm_id, limit=200):
            writer.writerow([
                row.id, row.recorded_at, row.device_id, row.source, row.data_type,
                row.soil_moisture, row.temperature, row.humidity, row.soil_ph,
                row.nitrogen or "", row.phosphorus or "", row.potassium or "",
            ])

    return buf.getvalue()
