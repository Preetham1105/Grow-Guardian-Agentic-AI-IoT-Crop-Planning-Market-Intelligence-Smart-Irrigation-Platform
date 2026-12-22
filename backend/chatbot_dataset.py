"""Knowledge retrieval and summary helpers backed by the 1,000-row agronomic CSV dataset."""

from __future__ import annotations

import csv
import math
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from statistics import mean
from typing import Any

DATASET_PATH = Path(__file__).resolve().parent / "data" / "chatbot_agri_dataset.csv"

CROP_KEYWORDS: dict[str, tuple[str, ...]] = {
    "Rice": ("rice", "paddy", "ಅಕ್ಕಿ", "ಭತ್ತ", "धान", "चावल", "நெல்", "அரிசி", "వరి", "നെല്ല്"),
    "Sugarcane": ("sugarcane", "cane", "ಕಬ್ಬು", "गन्ना", "கரும்பு", "చెరకు", "കരിമ്പ്"),
    "Ragi": ("ragi", "millet", "ರಾಗಿ", "रागी", "கேழ்வரகு", "రాగులు", "రాగి", "രാഗി"),
    "Maize": ("maize", "corn", "ಮೆಕ್ಕೆಜೋಳ", "ಮಕ್ಕಾ", "मक्का", "மக்காச்சோளம்", "మొక్కజొన్న", "ചോളം"),
    "Cotton": ("cotton", "ಹತ್ತಿ", "कपास", "பருத்தி", "పత్తి", "പരുത്തി"),
    "Groundnut": (
        "groundnut",
        "peanut",
        "ಕಡಲೆಕಾಯಿ",
        "ಶೇಂಗಾ",
        "मूंगफली",
        "நிலக்கடலை",
        "వేరుశనగ",
        "നിലക്കടല",
    ),
}


@lru_cache(maxsize=1)
def load_chatbot_dataset(path: Path = DATASET_PATH) -> tuple[dict[str, Any], ...]:
    """Load and parse the agronomic CSV dataset into immutable records."""
    if not path.exists():
        return ()

    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            records.append(
                {
                    "timestamp": row["Timestamp"],
                    "soil_moisture": float(row["Soil_Moisture"]),
                    "temperature": float(row["Temperature"]),
                    "humidity": float(row["Humidity"]),
                    "light_intensity": float(row["Light_Intensity"]),
                    "soil_ph": float(row["Soil_pH"]),
                    "nitrogen_n": float(row["Nitrogen_N"]),
                    "phosphorus_p": float(row["Phosphorus_P"]),
                    "potassium_k": float(row["Potassium_K"]),
                    "rainfall_forecast": float(row["Rainfall_Forecast"]),
                    "recommended_crop": row["Recommended_Crop"].strip(),
                    "water_req_liters": float(row["Water_Req_Liters"]),
                    "pump_action": int(float(row["Pump_Action"])),
                    "fertilizer_plan": row["Fertilizer_Plan"].strip(),
                    "system_alert": row["System_Alert"].strip(),
                }
            )
    return tuple(records)


def detect_crop_in_query(message: str) -> str | None:
    """Match any crop name in English or supported Indian languages."""
    q = (message or "").lower()
    for crop, aliases in CROP_KEYWORDS.items():
        if any(alias in q for alias in aliases):
            return crop
    return None


@lru_cache(maxsize=1)
def get_dataset_summary() -> dict[str, Any]:
    """Compute crop thresholds, NPK/fertilizer counts, and alert summaries from the CSV."""
    records = load_chatbot_dataset()
    if not records:
        return {"loaded": False, "total_records": 0}

    alert_counts = Counter(r["system_alert"] for r in records)
    fert_counts = Counter(r["fertilizer_plan"] for r in records)
    by_crop: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in records:
        by_crop[rec["recommended_crop"]].append(rec)

    crop_profiles: dict[str, dict[str, Any]] = {}
    for crop_name, rows in sorted(by_crop.items()):
        pump_rows = [r for r in rows if r["pump_action"] == 1]
        excess_rows = [r for r in rows if "Excess" in r["system_alert"]]
        crop_profiles[crop_name] = {
            "record_count": len(rows),
            "pump_on_count": len(pump_rows),
            "trigger_below_moisture_pct": round(
                max((r["soil_moisture"] for r in pump_rows), default=0.0), 1
            ),
            "excess_above_moisture_pct": round(
                min((r["soil_moisture"] for r in excess_rows), default=100.0), 1
            ),
            "avg_water_liters": round(mean(r["water_req_liters"] for r in pump_rows), 2)
            if pump_rows
            else 0.0,
            "water_range_liters": [
                round(min((r["water_req_liters"] for r in pump_rows), default=0.0), 2),
                round(max((r["water_req_liters"] for r in pump_rows), default=0.0), 2),
            ],
            "avg_npk": {
                "n": round(mean(r["nitrogen_n"] for r in rows), 1),
                "p": round(mean(r["phosphorus_p"] for r in rows), 1),
                "k": round(mean(r["potassium_k"] for r in rows), 1),
            },
        }

    pump_on_rows = [r for r in records if r["pump_action"] == 1]
    return {
        "loaded": True,
        "dataset_file": DATASET_PATH.name,
        "total_records": len(records),
        "date_range": {
            "start": records[0]["timestamp"],
            "end": records[-1]["timestamp"],
        },
        "averages": {
            "soil_moisture_pct": round(mean(r["soil_moisture"] for r in records), 1),
            "temperature_c": round(mean(r["temperature"] for r in records), 1),
            "humidity_pct": round(mean(r["humidity"] for r in records), 1),
            "soil_ph": round(mean(r["soil_ph"] for r in records), 2),
            "nitrogen_n": round(mean(r["nitrogen_n"] for r in records), 1),
            "phosphorus_p": round(mean(r["phosphorus_p"] for r in records), 1),
            "potassium_k": round(mean(r["potassium_k"] for r in records), 1),
            "water_liters_when_pump_on": round(
                mean(r["water_req_liters"] for r in pump_on_rows), 2
            )
            if pump_on_rows
            else 0.0,
        },
        "pump_on_events": len(pump_on_rows),
        "rain_deferrals": alert_counts.get(
            "Rain Forecasted - Irrigation Deferred (Water Saved)", 0
        ),
        "alert_counts": dict(alert_counts),
        "fertilizer_counts": dict(fert_counts),
        "agronomic_rules": {
            "ph_acidic": "Soil_pH < 5.8 -> Agricultural Lime (pH Correction)",
            "nitrogen_low": "Soil_pH >= 5.8 and Nitrogen_N < 45 -> Urea / Nitrogen Supplement",
            "pk_low": "Phosphorus_P < 25 or Potassium_K < 30 -> Balanced NPK 19:19:19",
            "rain_deferral": "Rainfall_Forecast >= 8.0 mm defers irrigation (Pump OFF) to save water",
        },
        "crop_profiles": crop_profiles,
    }


def _record_distance(
    rec: dict[str, Any],
    moisture: float,
    temperature: float,
    humidity: float,
    soil_ph: float,
    light_lux: float,
    rain_mm: float,
) -> float:
    """Normalized similarity score across sensor & rainfall dimensions."""
    d_moist = (rec["soil_moisture"] - moisture) / 20.0
    d_temp = (rec["temperature"] - temperature) / 6.0
    d_hum = (rec["humidity"] - humidity) / 20.0
    d_ph = (rec["soil_ph"] - soil_ph) / 1.0
    d_rain = (rec["rainfall_forecast"] - rain_mm) / 8.0
    d_lux = (
        math.log10(max(rec["light_intensity"], 1.0))
        - math.log10(max(light_lux, 1.0))
    ) / 3.0
    return (
        2.0 * d_moist * d_moist
        + 1.2 * d_ph * d_ph
        + d_temp * d_temp
        + 0.8 * d_hum * d_hum
        + d_rain * d_rain
        + 0.4 * d_lux * d_lux
    )


def find_similar_dataset_records(
    telemetry: dict[str, Any] | None,
    *,
    rain_mm: float = 0.0,
    crop_hint: str | None = None,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """Retrieve the closest matching CSV observations for live field conditions."""
    records = load_chatbot_dataset()
    if not records:
        return []

    t = telemetry or {}
    moisture = float(t.get("soil_moisture", 34.0))
    temperature = float(t.get("temperature", 28.0))
    humidity = float(t.get("humidity", 62.0))
    soil_ph = float(t.get("soil_ph", 6.5))
    light_lux = float(t.get("light_lux", 640.0))

    candidates = [
        r for r in records if crop_hint is None or r["recommended_crop"] == crop_hint
    ]
    if not candidates:
        candidates = list(records)

    ranked = sorted(
        candidates,
        key=lambda r: _record_distance(
            r,
            moisture=moisture,
            temperature=temperature,
            humidity=humidity,
            soil_ph=soil_ph,
            light_lux=light_lux,
            rain_mm=rain_mm,
        ),
    )

    return [
        {
            "timestamp": r["timestamp"],
            "soil_moisture_pct": r["soil_moisture"],
            "temperature_c": r["temperature"],
            "humidity_pct": r["humidity"],
            "soil_ph": r["soil_ph"],
            "npk": f"{int(r['nitrogen_n'])}:{int(r['phosphorus_p'])}:{int(r['potassium_k'])}",
            "rainfall_mm": r["rainfall_forecast"],
            "recommended_crop": r["recommended_crop"],
            "water_req_liters": r["water_req_liters"],
            "pump_action": r["pump_action"],
            "fertilizer_plan": r["fertilizer_plan"],
            "system_alert": r["system_alert"],
        }
        for r in ranked[:top_k]
    ]


def build_chatbot_dataset_context(
    latest_telemetry: dict[str, Any] | None,
    *,
    expected_rain_mm: float = 0.0,
    user_message: str = "",
) -> dict[str, Any]:
    """Assemble compact dataset evidence & statistics for OpenAI and offline chatbot."""
    summary = get_dataset_summary()
    if not summary.get("loaded"):
        return {"loaded": False}

    mentioned_crop = detect_crop_in_query(user_message)
    matches = find_similar_dataset_records(
        latest_telemetry,
        rain_mm=expected_rain_mm,
        crop_hint=mentioned_crop,
        top_k=3,
    )

    crop_profiles = summary["crop_profiles"]
    focused_profile = (
        {mentioned_crop: crop_profiles[mentioned_crop]}
        if mentioned_crop and mentioned_crop in crop_profiles
        else crop_profiles
    )

    return {
        "loaded": True,
        "total_records": summary["total_records"],
        "date_range": summary["date_range"],
        "averages": summary["averages"],
        "pump_on_events": summary["pump_on_events"],
        "rain_deferrals": summary["rain_deferrals"],
        "alert_counts": summary["alert_counts"],
        "fertilizer_counts": summary["fertilizer_counts"],
        "agronomic_rules": summary["agronomic_rules"],
        "mentioned_crop": mentioned_crop,
        "crop_profiles": focused_profile,
        "nearest_historical_matches": matches,
    }
