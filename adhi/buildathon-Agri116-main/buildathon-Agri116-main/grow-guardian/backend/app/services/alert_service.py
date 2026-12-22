from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import AlertRecord, FarmProfile, PumpControlState, SensorReadingRecord


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_alerts(farm_id: str, include_acknowledged: bool = True) -> List[AlertRecord]:
    raw = rtdb.get(f"alerts/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    items = []
    for k, val in raw.items():
        if not isinstance(val, dict):
            continue
        val.setdefault("id", k)
        if not include_acknowledged and val.get("is_acknowledged"):
            continue
        items.append(AlertRecord(**val))
    items.sort(key=lambda a: a.created_at, reverse=True)
    return items


def _has_recent_active_alert(farm_id: str, alert_type: str, hours: int = 2) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    for alert in list_alerts(farm_id, include_acknowledged=False):
        if alert.alert_type != alert_type:
            continue
        try:
            dt = datetime.fromisoformat(alert.created_at.replace("Z", "+00:00"))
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
    if _has_recent_active_alert(farm_id, alert_type, hours=dedupe_hours):
        return None
    payload = {
        "farm_id": farm_id,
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
    alert_id = rtdb.push(f"alerts/{farm_id}", payload)
    payload["id"] = alert_id
    return AlertRecord(**payload)


def acknowledge_alert(farm_id: str, alert_id: str) -> Optional[AlertRecord]:
    existing = rtdb.get(f"alerts/{farm_id}/{alert_id}")
    if not isinstance(existing, dict):
        return None
    updated = rtdb.patch(
        f"alerts/{farm_id}/{alert_id}",
        {"is_acknowledged": True, "acknowledged_at": _now_iso()},
    )
    updated.setdefault("id", alert_id)
    return AlertRecord(**updated)


def evaluate_sensor_and_system_alerts(
    farm: FarmProfile,
    reading: Optional[SensorReadingRecord],
    pump: Optional[PumpControlState] = None,
) -> List[AlertRecord]:
    created: List[AlertRecord] = []

    if reading:
        if reading.soil_moisture < farm.moisture_min_threshold:
            a1 = create_alert(
                farm.farm_id,
                "low_moisture",
                "critical" if reading.soil_moisture < farm.moisture_min_threshold - 10 else "warning",
                "Low Soil Moisture Detected",
                f"Soil moisture ({reading.soil_moisture:.1f}%) dropped below {farm.current_crop} threshold ({farm.moisture_min_threshold:.1f}%).",
                "soil_moisture",
                reading.soil_moisture,
                farm.moisture_min_threshold,
            )
            if a1:
                created.append(a1)

            a2 = create_alert(
                farm.farm_id,
                "irrigation_required",
                "warning",
                "Irrigation Required",
                f"Irrigation recommended to restore moisture toward target {farm.moisture_target:.1f}%.",
                "soil_moisture",
                reading.soil_moisture,
                farm.moisture_target,
            )
            if a2:
                created.append(a2)

        if reading.temperature > farm.temp_max_threshold:
            a = create_alert(
                farm.farm_id,
                "high_temperature",
                "critical" if reading.temperature > farm.temp_max_threshold + 4 else "warning",
                "High Temperature Alert",
                f"Ambient temperature {reading.temperature:.1f}°C exceeds {farm.temp_max_threshold:.1f}°C.",
                "temperature",
                reading.temperature,
                farm.temp_max_threshold,
            )
            if a:
                created.append(a)

        if reading.soil_ph < farm.ph_min_threshold or reading.soil_ph > farm.ph_max_threshold:
            bound = farm.ph_min_threshold if reading.soil_ph < farm.ph_min_threshold else farm.ph_max_threshold
            a = create_alert(
                farm.farm_id,
                "unsuitable_ph",
                "warning",
                "Unsuitable Soil pH Alert",
                f"Soil pH {reading.soil_ph:.2f} is outside optimal [{farm.ph_min_threshold:.1f}, {farm.ph_max_threshold:.1f}] range.",
                "soil_ph",
                reading.soil_ph,
                bound,
            )
            if a:
                created.append(a)

        # Check sensor disconnection if simulation mode is off and reading is stale
        if not farm.simulation_enabled:
            try:
                rec_dt = datetime.fromisoformat(reading.recorded_at.replace("Z", "+00:00"))
                if rec_dt.tzinfo is None:
                    rec_dt = rec_dt.replace(tzinfo=timezone.utc)
                age_sec = (datetime.now(timezone.utc) - rec_dt).total_seconds()
                if age_sec > settings.ESP32_DISCONNECT_TIMEOUT_SECONDS:
                    a = create_alert(
                        farm.farm_id,
                        "sensor_disconnection",
                        "critical",
                        "ESP32 Sensor Disconnected",
                        f"No ESP32 telemetry received for {int(age_sec)}s (limit {settings.ESP32_DISCONNECT_TIMEOUT_SECONDS}s). Hardware pump locked OFF safely.",
                        "heartbeat_age_sec",
                        age_sec,
                        float(settings.ESP32_DISCONNECT_TIMEOUT_SECONDS),
                    )
                    if a:
                        created.append(a)
            except Exception:
                pass

    if pump and pump.pump_on and pump.pump_started_at:
        try:
            start_dt = datetime.fromisoformat(pump.pump_started_at.replace("Z", "+00:00"))
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            runtime_min = (datetime.now(timezone.utc) - start_dt).total_seconds() / 60.0
            if runtime_min >= pump.max_runtime_minutes:
                a = create_alert(
                    farm.farm_id,
                    "pump_runtime_exceeded",
                    "critical",
                    "Pump Max Runtime Limit Reached",
                    f"Water pump ran for {runtime_min:.1f} min (limit {pump.max_runtime_minutes} min). Safety auto-shutdown triggered.",
                    "pump_runtime_minutes",
                    runtime_min,
                    float(pump.max_runtime_minutes),
                )
                if a:
                    created.append(a)
        except Exception:
            pass

    return created
