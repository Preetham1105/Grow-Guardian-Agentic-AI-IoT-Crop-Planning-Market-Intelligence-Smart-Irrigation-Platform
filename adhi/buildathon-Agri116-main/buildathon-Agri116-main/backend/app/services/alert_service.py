from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import AlertRecord, FarmProfile, PumpControlState, SensorReadingOut


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_alerts(farm_id: str = "farm-mandya-01", include_acknowledged: bool = True) -> List[AlertRecord]:
    raw = rtdb.get(f"alerts/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    out: List[AlertRecord] = []
    for key, val in raw.items():
        if not isinstance(val, dict):
            continue
        val.setdefault("id", key)
        if not include_acknowledged and val.get("is_acknowledged"):
            continue
        out.append(AlertRecord(**val))
    out.sort(key=lambda a: a.created_at, reverse=True)
    return out


def _recent_unacknowledged(farm_id: str, alert_type: str, hours: int = 2) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    for item in list_alerts(farm_id, include_acknowledged=False):
        if item.alert_type != alert_type:
            continue
        try:
            dt = datetime.fromisoformat(item.created_at.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt >= cutoff:
                return True
        except Exception:
            return True
    return False


def create_alert(
    farm_id: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    metric_name: str,
    metric_value: float,
    threshold_value: float,
    dedupe_hours: int = 2,
) -> Optional[AlertRecord]:
    if _recent_unacknowledged(farm_id, alert_type, hours=dedupe_hours):
        return None
    doc = {
        "alert_type": alert_type,
        "severity": severity,
        "title": title,
        "message": message,
        "metric_name": metric_name,
        "metric_value": round(float(metric_value), 2),
        "threshold_value": round(float(threshold_value), 2),
        "is_acknowledged": False,
        "created_at": _now_iso(),
        "acknowledged_at": None,
    }
    key = rtdb.push(f"alerts/{farm_id}", doc)
    doc["id"] = key
    return AlertRecord(**doc)


def acknowledge_alert(alert_id: str, farm_id: str = "farm-mandya-01") -> Optional[AlertRecord]:
    existing = rtdb.get(f"alerts/{farm_id}/{alert_id}")
    if not isinstance(existing, dict):
        return None
    updated = rtdb.patch(
        f"alerts/{farm_id}/{alert_id}",
        {"is_acknowledged": True, "acknowledged_at": _now_iso()},
    )
    updated.setdefault("id", alert_id)
    return AlertRecord(**updated)


def evaluate_alerts(
    farm: FarmProfile,
    reading: Optional[SensorReadingOut],
    pump: Optional[PumpControlState] = None,
) -> List[AlertRecord]:
    created: List[AlertRecord] = []

    if reading:
        if reading.soil_moisture < farm.moistureMinThreshold:
            a1 = create_alert(
                farm.farmId,
                "low_moisture",
                "critical" if reading.soil_moisture < farm.moistureMinThreshold - 10 else "warning",
                "Low Soil Moisture Alert",
                f"Soil moisture ({reading.soil_moisture:.1f}%) fell below {farm.currentCrop} threshold ({farm.moistureMinThreshold:.1f}%).",
                "soil_moisture",
                reading.soil_moisture,
                farm.moistureMinThreshold,
            )
            if a1:
                created.append(a1)

            a2 = create_alert(
                farm.farmId,
                "irrigation_required",
                "warning",
                "Irrigation Required",
                f"Irrigation recommended to restore moisture toward target {farm.moistureTarget:.1f}%.",
                "soil_moisture",
                reading.soil_moisture,
                farm.moistureTarget,
            )
            if a2:
                created.append(a2)

        if reading.temperature > farm.tempMaxThreshold:
            a = create_alert(
                farm.farmId,
                "high_temperature",
                "critical" if reading.temperature > farm.tempMaxThreshold + 4 else "warning",
                "High Temperature Alert",
                f"DHT22 temperature {reading.temperature:.1f}°C exceeds {farm.tempMaxThreshold:.1f}°C limit.",
                "temperature",
                reading.temperature,
                farm.tempMaxThreshold,
            )
            if a:
                created.append(a)

        if reading.soil_ph < farm.phMinThreshold or reading.soil_ph > farm.phMaxThreshold:
            bound = farm.phMinThreshold if reading.soil_ph < farm.phMinThreshold else farm.phMaxThreshold
            a = create_alert(
                farm.farmId,
                "unsuitable_ph",
                "warning",
                "Unsuitable Soil pH Alert",
                f"Measured soil pH ({reading.soil_ph:.2f}) is outside safe range [{farm.phMinThreshold:.1f}, {farm.phMaxThreshold:.1f}].",
                "soil_ph",
                reading.soil_ph,
                bound,
            )
            if a:
                created.append(a)

        if not farm.simulationEnabled:
            try:
                rec_dt = datetime.fromisoformat(reading.recorded_at.replace("Z", "+00:00"))
                if rec_dt.tzinfo is None:
                    rec_dt = rec_dt.replace(tzinfo=timezone.utc)
                age = (datetime.now(timezone.utc) - rec_dt).total_seconds()
                if age > settings.ESP32_DISCONNECT_TIMEOUT_SECONDS:
                    a = create_alert(
                        farm.farmId,
                        "sensor_disconnection",
                        "critical",
                        "ESP32 Sensor Disconnected",
                        f"No ESP32 heartbeat for {int(age)}s. Pump locked OFF for hardware safety.",
                        "heartbeat_age_sec",
                        age,
                        float(settings.ESP32_DISCONNECT_TIMEOUT_SECONDS),
                    )
                    if a:
                        created.append(a)
            except Exception:
                pass

    if pump and pump.pumpOn and pump.startedAt:
        try:
            start_dt = datetime.fromisoformat(pump.startedAt.replace("Z", "+00:00"))
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            runtime_min = (datetime.now(timezone.utc) - start_dt).total_seconds() / 60.0
            if runtime_min >= pump.maxRuntimeMinutes:
                a = create_alert(
                    farm.farmId,
                    "pump_runtime_exceeded",
                    "critical",
                    "Pump Running Too Long",
                    f"Pump exceeded {pump.maxRuntimeMinutes} min safety runtime limit and was auto-stopped.",
                    "pump_runtime_minutes",
                    runtime_min,
                    float(pump.maxRuntimeMinutes),
                )
                if a:
                    created.append(a)
        except Exception:
            pass

    return created
