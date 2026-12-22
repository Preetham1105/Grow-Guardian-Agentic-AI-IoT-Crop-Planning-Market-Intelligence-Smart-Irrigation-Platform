from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import (
    FarmProfile,
    IrrigationHistoryRecord,
    IrrigationManualRequest,
    IrrigationModeRequest,
    PumpControlState,
    SensorReadingOut,
)
from app.services.alert_service import create_alert
from app.services.sensor_service import get_esp32_connection_status, get_farm_profile, get_latest_sensor


FLOW_RATE_LITERS_PER_MIN = 35.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_pump_status(farm_id: str = "farm-mandya-01") -> PumpControlState:
    raw = rtdb.get("controls")
    if isinstance(raw, dict):
        return PumpControlState(**raw)
    farm = get_farm_profile(farm_id)
    initial = PumpControlState(
        mode="Auto",
        pumpOn=False,
        emergencyStop=False,
        safetyAuthorized=False,
        maxRuntimeMinutes=settings.DEFAULT_MAX_PUMP_RUNTIME_MINUTES,
        isSimulated=farm.simulationEnabled,
        hardwareConnected=not farm.simulationEnabled,
        lastReason="Initialized in safe Automatic OFF state.",
        updatedAt=_now_iso(),
    )
    rtdb.set("controls", initial.model_dump())
    return initial


def list_irrigation_history(farm_id: str = "farm-mandya-01", limit: int = 40) -> List[IrrigationHistoryRecord]:
    raw = rtdb.get(f"irrigation_history/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    events: List[IrrigationHistoryRecord] = []
    for k, val in raw.items():
        if isinstance(val, dict):
            val.setdefault("id", k)
            events.append(IrrigationHistoryRecord(**val))
    events.sort(key=lambda e: e.started_at, reverse=True)
    return events[:limit]


def _start_history_run(
    farm: FarmProfile,
    pump: PumpControlState,
    trigger_source: str,
    moisture_before: float,
    safety_authorized: bool,
    notes: str,
) -> str:
    now_iso = _now_iso()
    doc = {
        "mode": pump.mode,
        "trigger_source": trigger_source,
        "action": "on",
        "pump_type": "simulated" if farm.simulationEnabled else "hardware",
        "safety_authorized": safety_authorized,
        "duration_minutes": 0.0,
        "estimated_water_liters": 0.0,
        "moisture_before": round(moisture_before, 2),
        "moisture_after": None,
        "status": "running",
        "notes": notes,
        "started_at": now_iso,
        "ended_at": None,
    }
    return rtdb.push(f"irrigation_history/{farm.farmId}", doc)


def _close_history_run(
    farm_id: str,
    pump: PumpControlState,
    moisture_after: Optional[float],
    final_status: str,
    notes: str,
) -> None:
    if not pump.activeRunId:
        return
    existing = rtdb.get(f"irrigation_history/{farm_id}/{pump.activeRunId}")
    if not isinstance(existing, dict):
        return
    now_iso = _now_iso()
    try:
        start_dt = datetime.fromisoformat(existing["started_at"].replace("Z", "+00:00"))
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)
        elapsed_min = max(0.2, round((datetime.now(timezone.utc) - start_dt).total_seconds() / 60.0, 2))
    except Exception:
        elapsed_min = 1.0
    liters = round(elapsed_min * FLOW_RATE_LITERS_PER_MIN, 1)
    rtdb.patch(
        f"irrigation_history/{farm_id}/{pump.activeRunId}",
        {
            "duration_minutes": elapsed_min,
            "estimated_water_liters": liters,
            "moisture_after": round(moisture_after, 2) if moisture_after is not None else None,
            "status": final_status,
            "notes": notes,
            "ended_at": now_iso,
        },
    )


def switch_irrigation_mode(payload: IrrigationModeRequest, farm_id: str = "farm-mandya-01") -> PumpControlState:
    canonical_mode = "Auto" if payload.mode.lower() == "auto" else "Manual"
    now_iso = _now_iso()
    reason = (
        "Manual mode active: automatic threshold rules will NOT override manual pump commands."
        if canonical_mode == "Manual"
        else "Automatic mode resumed: monitoring soil moisture against crop target thresholds."
    )
    updated = rtdb.patch("controls", {"mode": canonical_mode, "lastReason": reason, "updatedAt": now_iso})
    pump = PumpControlState(**updated)
    if canonical_mode == "Auto":
        farm = get_farm_profile(farm_id)
        latest = get_latest_sensor(farm_id)
        pump = evaluate_automatic_irrigation(farm, latest)
    return pump


def evaluate_automatic_irrigation(
    farm: FarmProfile,
    latest: Optional[SensorReadingOut],
) -> PumpControlState:
    pump = get_pump_status(farm.farmId)
    conn = get_esp32_connection_status(farm, latest)
    now_iso = _now_iso()

    # Safety Guard 1: Emergency STOP lock
    if pump.emergencyStop:
        if pump.pumpOn:
            _close_history_run(
                farm.farmId,
                pump,
                latest.soil_moisture if latest else None,
                "emergency_stopped",
                "Emergency STOP active.",
            )
            updated = rtdb.patch(
                "controls",
                {"pumpOn": False, "activeRunId": None, "startedAt": None, "updatedAt": now_iso},
            )
            return PumpControlState(**updated)
        return pump

    # Safety Guard 2: ESP32 disconnect safety shutdown in physical hardware mode
    if not farm.simulationEnabled and not conn["connected"]:
        if pump.pumpOn:
            _close_history_run(
                farm.farmId,
                pump,
                latest.soil_moisture if latest else None,
                "completed",
                "Auto-stopped safely due to ESP32 sensor disconnection.",
            )
        updated = rtdb.patch(
            "controls",
            {
                "pumpOn": False,
                "hardwareConnected": False,
                "activeRunId": None,
                "startedAt": None,
                "lastReason": "ESP32 disconnected: physical pump locked OFF for safety.",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    # Safety Guard 3: Maximum continuous runtime cap
    if pump.pumpOn and pump.startedAt:
        try:
            start_dt = datetime.fromisoformat(pump.startedAt.replace("Z", "+00:00"))
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            runtime_min = (datetime.now(timezone.utc) - start_dt).total_seconds() / 60.0
            if runtime_min >= pump.maxRuntimeMinutes:
                _close_history_run(
                    farm.farmId,
                    pump,
                    latest.soil_moisture if latest else None,
                    "completed",
                    f"Max safety runtime ({pump.maxRuntimeMinutes} min) reached; pump stopped.",
                )
                create_alert(
                    farm.farmId,
                    "pump_runtime_exceeded",
                    "critical",
                    "Pump Max Runtime Limit Reached",
                    f"Water pump exceeded {pump.maxRuntimeMinutes} min safety limit and shut down automatically.",
                    "pump_runtime_minutes",
                    runtime_min,
                    float(pump.maxRuntimeMinutes),
                )
                updated = rtdb.patch(
                    "controls",
                    {
                        "pumpOn": False,
                        "activeRunId": None,
                        "startedAt": None,
                        "lastReason": f"Safety auto-cutoff after {pump.maxRuntimeMinutes} min max runtime.",
                        "updatedAt": now_iso,
                    },
                )
                return PumpControlState(**updated)
        except Exception:
            pass

    # Strict Manual Override Protection: Auto logic NEVER overrides Manual Mode
    if pump.mode == "Manual" or not latest:
        return pump

    moisture = latest.soil_moisture
    is_sim = farm.simulationEnabled

    if not pump.pumpOn and moisture < farm.moistureMinThreshold:
        if not is_sim and not pump.safetyAuthorized:
            updated = rtdb.patch(
                "controls",
                {
                    "lastReason": (
                        f"Moisture ({moisture:.1f}%) below threshold ({farm.moistureMinThreshold:.1f}%), "
                        "awaiting explicit user hardware safety authorization."
                    ),
                    "updatedAt": now_iso,
                },
            )
            return PumpControlState(**updated)

        run_id = _start_history_run(
            farm,
            pump,
            trigger_source="auto_threshold",
            moisture_before=moisture,
            safety_authorized=True if is_sim else pump.safetyAuthorized,
            notes=f"Auto ON: Moisture {moisture:.1f}% < {farm.moistureMinThreshold:.1f}% for {farm.currentCrop}.",
        )
        updated = rtdb.patch(
            "controls",
            {
                "pumpOn": True,
                "isSimulated": is_sim,
                "activeRunId": run_id,
                "startedAt": now_iso,
                "lastReason": f"Auto ON: Moisture ({moisture:.1f}%) < threshold ({farm.moistureMinThreshold:.1f}%).",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    if pump.pumpOn and moisture >= farm.moistureTarget:
        _close_history_run(
            farm.farmId,
            pump,
            moisture,
            "completed",
            f"Auto OFF: Target soil moisture ({farm.moistureTarget:.1f}%) reached at {moisture:.1f}%.",
        )
        updated = rtdb.patch(
            "controls",
            {
                "pumpOn": False,
                "activeRunId": None,
                "startedAt": None,
                "lastReason": f"Auto OFF: Target moisture ({farm.moistureTarget:.1f}%) reached at {moisture:.1f}%.",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    return pump


def execute_manual_pump(payload: IrrigationManualRequest, farm_id: str = "farm-mandya-01") -> PumpControlState:
    farm = get_farm_profile(farm_id)
    pump = get_pump_status(farm_id)
    latest = get_latest_sensor(farm_id)
    moisture = latest.soil_moisture if latest else 45.0
    now_iso = _now_iso()

    if payload.action == "emergency_stop":
        if pump.pumpOn:
            _close_history_run(
                farm_id,
                pump,
                moisture,
                "emergency_stopped",
                payload.notes or f"EMERGENCY STOP triggered by {payload.operator_email}.",
            )
        else:
            rtdb.push(
                f"irrigation_history/{farm_id}",
                {
                    "mode": pump.mode,
                    "trigger_source": "emergency_stop",
                    "action": "emergency_stop",
                    "pump_type": "simulated" if farm.simulationEnabled else "hardware",
                    "safety_authorized": True,
                    "duration_minutes": 0.0,
                    "estimated_water_liters": 0.0,
                    "moisture_before": moisture,
                    "moisture_after": moisture,
                    "status": "emergency_stopped",
                    "notes": payload.notes or f"Emergency STOP latched by {payload.operator_email}.",
                    "started_at": now_iso,
                    "ended_at": now_iso,
                },
            )
        updated = rtdb.patch(
            "controls",
            {
                "pumpOn": False,
                "emergencyStop": True,
                "safetyAuthorized": False,
                "activeRunId": None,
                "startedAt": None,
                "lastReason": f"EMERGENCY STOP latched by {payload.operator_email}.",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    if payload.action == "reset_emergency":
        updated = rtdb.patch(
            "controls",
            {
                "emergencyStop": False,
                "lastReason": f"Emergency lock cleared by {payload.operator_email}. Pump remains OFF.",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    if payload.action == "off":
        if pump.pumpOn:
            _close_history_run(
                farm_id,
                pump,
                moisture,
                "completed",
                payload.notes or f"Manual Pump OFF by {payload.operator_email}.",
            )
        updated = rtdb.patch(
            "controls",
            {
                "mode": "Manual",
                "pumpOn": False,
                "activeRunId": None,
                "startedAt": None,
                "lastReason": f"Manual Pump OFF by {payload.operator_email}.",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    # ── Manual ON with explicit safety check ────────────────────────────────
    if pump.emergencyStop:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Emergency STOP is active. Reset the emergency lock before turning ON the pump.",
        )

    if not payload.user_authorized or payload.safety_code.strip() != settings.PUMP_SAFETY_CODE:
        rtdb.push(
            f"irrigation_history/{farm_id}",
            {
                "mode": pump.mode,
                "trigger_source": "manual_blocked",
                "action": "on",
                "pump_type": "simulated" if farm.simulationEnabled else "hardware",
                "safety_authorized": False,
                "duration_minutes": 0.0,
                "estimated_water_liters": 0.0,
                "moisture_before": moisture,
                "moisture_after": moisture,
                "status": "blocked",
                "notes": "Blocked: missing user authorization or invalid safety confirmation code.",
                "started_at": now_iso,
                "ended_at": now_iso,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Authorization required: confirm user authorization and enter '{settings.PUMP_SAFETY_CODE}'.",
        )

    if not farm.simulationEnabled:
        conn = get_esp32_connection_status(farm, latest)
        if not conn["connected"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="ESP32 hardware node is disconnected. Physical relay start blocked for safety.",
            )

    if pump.pumpOn:
        updated = rtdb.patch(
            "controls",
            {
                "mode": "Manual",
                "safetyAuthorized": True,
                "lastReason": f"Manual ON override locked by {payload.operator_email}.",
                "updatedAt": now_iso,
            },
        )
        return PumpControlState(**updated)

    is_sim = farm.simulationEnabled
    run_id = _start_history_run(
        farm,
        pump,
        trigger_source="manual_authorized",
        moisture_before=moisture,
        safety_authorized=True,
        notes=payload.notes or f"Manual ON authorized by {payload.operator_email}.",
    )
    updated = rtdb.patch(
        "controls",
        {
            "mode": "Manual",
            "pumpOn": True,
            "isSimulated": is_sim,
            "safetyAuthorized": True,
            "activeRunId": run_id,
            "startedAt": now_iso,
            "lastReason": f"Manual ON ({'SIMULATED' if is_sim else 'HARDWARE'}) authorized by {payload.operator_email}.",
            "updatedAt": now_iso,
        },
    )
    return PumpControlState(**updated)
