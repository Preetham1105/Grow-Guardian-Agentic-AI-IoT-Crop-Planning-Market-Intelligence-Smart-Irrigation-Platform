import math
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import FarmProfile, PumpControlState, SensorIngestPayload, SensorReadingRecord


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_farm_profile(farm_id: str = "farm-mandya-01") -> FarmProfile:
    raw = rtdb.get(f"farms/{farm_id}")
    if isinstance(raw, dict):
        raw.setdefault("farm_id", farm_id)
        return FarmProfile(**raw)
    default_farm = FarmProfile(farm_id=farm_id)
    rtdb.set(f"farms/{farm_id}", default_farm.model_dump())
    return default_farm


def get_latest_sensor(farm_id: str) -> Optional[SensorReadingRecord]:
    raw = rtdb.get(f"sensor_latest/{farm_id}")
    if isinstance(raw, dict):
        raw.setdefault("id", "latest")
        return SensorReadingRecord(**raw)
    return None


def get_sensor_history(farm_id: str, limit: int = 50) -> List[SensorReadingRecord]:
    raw = rtdb.get(f"sensor_readings/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    rows = []
    for k, val in raw.items():
        if isinstance(val, dict):
            val.setdefault("id", k)
            rows.append(SensorReadingRecord(**val))
    rows.sort(key=lambda r: r.recorded_at)
    return rows[-limit:]


def get_sensor_connection_status(farm: FarmProfile, latest: Optional[SensorReadingRecord]) -> Dict[str, Any]:
    if not latest:
        return {
            "connected": False,
            "mode": "simulation" if farm.simulation_enabled else "hardware",
            "status_label": "No Telemetry Yet",
            "seconds_since_last_reading": None,
        }
    try:
        dt = datetime.fromisoformat(latest.recorded_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
    except Exception:
        age = 9999

    timeout = settings.ESP32_DISCONNECT_TIMEOUT_SECONDS
    is_sim = latest.data_type == "simulated" or farm.simulation_enabled
    connected = age <= (timeout * 2 if is_sim else timeout)
    return {
        "connected": connected,
        "mode": "simulation" if is_sim else "hardware_esp32",
        "status_label": (
            "Simulation Streaming" if (is_sim and connected)
            else "ESP32 Online" if connected
            else "ESP32 Disconnected"
        ),
        "seconds_since_last_reading": age,
        "device_id": latest.device_id,
    }


def ingest_sensor_reading(payload: SensorIngestPayload) -> SensorReadingRecord:
    farm = get_farm_profile(payload.farm_id)
    now_iso = _now_iso()
    data_type = "measured" if payload.source == "esp32" else "simulated"

    record_dict = {
        "farm_id": payload.farm_id,
        "device_id": payload.device_id,
        "soil_moisture": round(payload.soil_moisture, 2),
        "temperature": round(payload.temperature, 2),
        "humidity": round(payload.humidity, 2),
        "soil_ph": round(payload.soil_ph, 2),
        "light_intensity": round(payload.light_intensity, 1) if payload.light_intensity is not None else None,
        "nitrogen": round(payload.nitrogen, 1),
        "phosphorus": round(payload.phosphorus, 1),
        "potassium": round(payload.potassium, 1),
        "rainfall_mm": round(payload.rainfall_mm, 1),
        "source": payload.source,
        "data_type": data_type,
        "recorded_at": now_iso,
    }
    key = rtdb.push(f"sensor_readings/{payload.farm_id}", record_dict)
    record_dict["id"] = key
    rtdb.set(f"sensor_latest/{payload.farm_id}", record_dict)

    if payload.source == "esp32":
        rtdb.patch(
            f"pump_controls/{payload.farm_id}",
            {"hardware_connected": True, "is_simulated": False, "updated_at": now_iso},
        )

    # Trim old history in local/RTDB view if >120 items to keep payload snappy
    all_raw = rtdb.get(f"sensor_readings/{payload.farm_id}") or {}
    if isinstance(all_raw, dict) and len(all_raw) > 120:
        sorted_keys = sorted(
            all_raw.keys(),
            key=lambda k: all_raw[k].get("recorded_at", "") if isinstance(all_raw[k], dict) else "",
        )
        for old_key in sorted_keys[:-100]:
            rtdb.set(f"sensor_readings/{payload.farm_id}/{old_key}", None)

    return SensorReadingRecord(**record_dict)


def generate_simulated_sensor_reading(farm_id: str = "farm-mandya-01") -> SensorReadingRecord:
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    pump_raw = rtdb.get(f"pump_controls/{farm_id}")
    pump_on = bool(pump_raw.get("pump_on")) if isinstance(pump_raw, dict) else False

    hour = datetime.now().hour + datetime.now().minute / 60.0
    solar = max(0.0, math.sin(((hour - 6.0) / 12.0) * math.pi)) if 6.0 <= hour <= 18.0 else 0.0

    prev_m = latest.soil_moisture if latest else 46.0
    prev_t = latest.temperature if latest else 27.5
    prev_h = latest.humidity if latest else 64.0
    prev_ph = latest.soil_ph if latest else 6.5

    target_t = 22.0 + 10.0 * solar + random.uniform(-0.5, 0.5)
    new_t = max(14.0, min(42.0, prev_t * 0.72 + target_t * 0.28))

    target_h = 78.0 - 25.0 * solar + random.uniform(-1.5, 1.5)
    new_h = max(25.0, min(94.0, prev_h * 0.72 + target_h * 0.28))

    if pump_on:
        moisture_delta = random.uniform(2.8, 4.5)
        new_tank = max(0.0, farm.water_tank_liters - random.uniform(22.0, 38.0))
        rtdb.patch(f"farms/{farm_id}", {"water_tank_liters": round(new_tank, 1)})
    else:
        evap = 0.25 + 0.4 * solar + max(0.0, (new_t - 28.0) * 0.05)
        moisture_delta = -evap + random.uniform(-0.15, 0.1)

    new_m = max(14.0, min(90.0, prev_m + moisture_delta))
    new_ph = max(4.8, min(8.3, prev_ph + random.uniform(-0.03, 0.03)))
    new_light = round(max(10.0, 62000.0 * solar * random.uniform(0.88, 1.04)) if solar > 0 else random.uniform(10.0, 35.0), 1)

    payload = SensorIngestPayload(
        farm_id=farm_id,
        device_id=f"{farm.esp32_device_id}-sim",
        soil_moisture=round(new_m, 2),
        temperature=round(new_t, 2),
        humidity=round(new_h, 2),
        soil_ph=round(new_ph, 2),
        light_intensity=new_light,
        nitrogen=latest.nitrogen if latest else 78.0,
        phosphorus=latest.phosphorus if latest else 44.0,
        potassium=latest.potassium if latest else 46.0,
        rainfall_mm=latest.rainfall_mm if latest else 68.0,
        source="simulation",
    )
    return ingest_sensor_reading(payload)
