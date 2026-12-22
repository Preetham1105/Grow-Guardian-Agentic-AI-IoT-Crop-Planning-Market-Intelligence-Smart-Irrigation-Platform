import math
import random
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import FarmProfile, SensorIngestPayload, SensorReadingOut


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_farm_profile(farm_id: str = "farm-mandya-01") -> FarmProfile:
    raw = rtdb.get("farm")
    if isinstance(raw, dict):
        raw.setdefault("farmId", farm_id)
        return FarmProfile(**raw)
    default_farm = FarmProfile(farmId=farm_id)
    rtdb.set("farm", default_farm.model_dump())
    return default_farm


def get_latest_sensor(farm_id: str = "farm-mandya-01") -> Optional[SensorReadingOut]:
    raw = rtdb.get("sensors")
    if not isinstance(raw, dict):
        return None
    # Normalize camelCase Firebase RTDB keys used by React hook + snake_case backend keys
    soil_m = raw.get("soil_moisture", raw.get("soilMoisture"))
    temp = raw.get("temperature")
    hum = raw.get("humidity")
    ph = raw.get("soil_ph", raw.get("soilPh"))
    if soil_m is None or temp is None or hum is None or ph is None:
        return None
    return SensorReadingOut(
        id=str(raw.get("id", "latest")),
        farm_id=str(raw.get("farm_id", farm_id)),
        device_id=str(raw.get("device_id", raw.get("deviceId", "esp32-gg-01"))),
        soil_moisture=float(soil_m),
        temperature=float(temp),
        humidity=float(hum),
        soil_ph=float(ph),
        nitrogen=raw.get("nitrogen"),
        phosphorus=raw.get("phosphorus"),
        potassium=raw.get("potassium"),
        rainfall=raw.get("rainfall"),
        source=str(raw.get("source", "simulation")),
        data_type=str(raw.get("data_type", raw.get("dataType", "simulated"))),
        recorded_at=str(raw.get("recorded_at", raw.get("recordedAt", _now_iso()))),
    )


def get_sensor_history(farm_id: str = "farm-mandya-01", limit: int = 50) -> List[SensorReadingOut]:
    raw = rtdb.get(f"sensor_history/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    rows: List[SensorReadingOut] = []
    for k, val in raw.items():
        if isinstance(val, dict):
            val.setdefault("id", k)
            rows.append(SensorReadingOut(**val))
    rows.sort(key=lambda r: r.recorded_at)
    return rows[-limit:]


def get_esp32_connection_status(farm: FarmProfile, latest: Optional[SensorReadingOut]) -> Dict[str, Any]:
    if not latest:
        return {
            "connected": False,
            "mode": "simulation" if farm.simulationEnabled else "hardware",
            "status_label": "No Telemetry Received",
            "seconds_since_last_reading": None,
            "device_id": farm.esp32DeviceId,
        }
    try:
        dt = datetime.fromisoformat(latest.recorded_at.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age = max(0, int((datetime.now(timezone.utc) - dt).total_seconds()))
    except Exception:
        age = 9999

    is_sim = latest.data_type == "simulated" or farm.simulationEnabled
    timeout = settings.ESP32_DISCONNECT_TIMEOUT_SECONDS
    connected = age <= (timeout * 2 if is_sim else timeout)
    return {
        "connected": connected,
        "mode": "simulation" if is_sim else "esp32_hardware",
        "status_label": (
            "Simulation Mode Active" if (is_sim and connected)
            else "ESP32 Connected" if connected
            else "ESP32 Disconnected"
        ),
        "seconds_since_last_reading": age,
        "device_id": latest.device_id,
    }


def ingest_sensor_reading(payload: SensorIngestPayload) -> SensorReadingOut:
    now_iso = _now_iso()
    data_type = "measured" if payload.source == "esp32" else "simulated"

    history_doc: Dict[str, Any] = {
        "farm_id": payload.farm_id,
        "device_id": payload.device_id,
        "soil_moisture": round(payload.soil_moisture, 2),
        "temperature": round(payload.temperature, 2),
        "humidity": round(payload.humidity, 2),
        "soil_ph": round(payload.soil_ph, 2),
        "nitrogen": round(payload.nitrogen, 1) if payload.nitrogen is not None else None,
        "phosphorus": round(payload.phosphorus, 1) if payload.phosphorus is not None else None,
        "potassium": round(payload.potassium, 1) if payload.potassium is not None else None,
        "rainfall": round(payload.rainfall, 1) if payload.rainfall is not None else None,
        "source": payload.source,
        "data_type": data_type,
        "recorded_at": now_iso,
    }
    key = rtdb.push(f"sensor_history/{payload.farm_id}", history_doc)
    history_doc["id"] = key

    # Write unified `sensors/` RTDB node (compatible with React useFirebase hook + backend)
    rtdb.set(
        "sensors",
        {
            **history_doc,
            "soilMoisture": history_doc["soil_moisture"],
            "soilPh": history_doc["soil_ph"],
            "dataType": data_type,
            "deviceId": payload.device_id,
            "recordedAt": now_iso,
        },
    )

    if payload.source == "esp32":
        rtdb.patch("controls", {"hardwareConnected": True, "isSimulated": False, "updatedAt": now_iso})

    # Keep history trimmed cleanly
    all_raw = rtdb.get(f"sensor_history/{payload.farm_id}") or {}
    if isinstance(all_raw, dict) and len(all_raw) > 120:
        ordered = sorted(
            all_raw.keys(),
            key=lambda k: all_raw[k].get("recorded_at", "") if isinstance(all_raw[k], dict) else "",
        )
        for old_k in ordered[:-100]:
            rtdb.set(f"sensor_history/{payload.farm_id}/{old_k}", None)

    return SensorReadingOut(**history_doc)


def generate_simulated_reading(farm_id: str = "farm-mandya-01") -> SensorReadingOut:
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    controls = rtdb.get("controls") or {}
    pump_on = bool(controls.get("pumpOn")) if isinstance(controls, dict) else False

    hour = datetime.now().hour + datetime.now().minute / 60.0
    solar = max(0.0, math.sin(((hour - 6.0) / 12.0) * math.pi)) if 6.0 <= hour <= 18.0 else 0.0

    prev_m = latest.soil_moisture if latest else 45.0
    prev_t = latest.temperature if latest else 27.4
    prev_h = latest.humidity if latest else 64.5
    prev_ph = latest.soil_ph if latest else 6.5

    target_t = 22.0 + 10.0 * solar + random.uniform(-0.5, 0.5)
    new_t = max(14.0, min(42.0, prev_t * 0.72 + target_t * 0.28))

    target_h = 78.0 - 25.0 * solar + random.uniform(-1.5, 1.5)
    new_h = max(25.0, min(94.0, prev_h * 0.72 + target_h * 0.28))

    if pump_on:
        moisture_delta = random.uniform(3.0, 4.8)
    else:
        evap = 0.25 + 0.4 * solar + max(0.0, (new_t - 28.0) * 0.05)
        moisture_delta = -evap + random.uniform(-0.15, 0.1)

    new_m = max(14.0, min(90.0, prev_m + moisture_delta))
    new_ph = max(4.8, min(8.2, prev_ph + random.uniform(-0.03, 0.03)))

    payload = SensorIngestPayload(
        farm_id=farm_id,
        device_id=f"{farm.esp32DeviceId}-sim",
        soil_moisture=round(new_m, 2),
        temperature=round(new_t, 2),
        humidity=round(new_h, 2),
        soil_ph=round(new_ph, 2),
        nitrogen=latest.nitrogen if latest else None,
        phosphorus=latest.phosphorus if latest else None,
        potassium=latest.potassium if latest else None,
        rainfall=latest.rainfall if latest else None,
        source="simulation",
    )
    return ingest_sensor_reading(payload)
