from datetime import datetime, timezone
from typing import List, Optional

from fastapi import HTTPException, status

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import (
    FarmProfile,
    IrrigationEvent,
    PumpCommandRequest,
    PumpControlState,
    PumpModeRequest,
    SensorReadingRecord,
)
from app.services.alert_service import create_alert
from app.services.iot_service import get_farm_profile, get_latest_sensor, get_sensor_connection_status


FLOW_RATE_LITERS_PER_MIN = 35.0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_pump_state(farm_id: str) -> PumpControlState:
    raw = rtdb.get(f"pump_controls/{farm_id}")
    if isinstance(raw, dict):
        raw.setdefault("farm_id", farm_id)
        return PumpControlState(**raw)
    farm = get_farm_profile(farm_id)
    initial = PumpControlState(
        farm_id=farm_id,
        mode="auto",
        pump_on=False,
        is_simulated=farm.simulation_enabled,
        hardware_connected=not farm.simulation_enabled,
        safety_authorized=False,
        emergency_stop=False,
        max_runtime_minutes=settings.DEFAULT_MAX_PUMP_RUNTIME_MINUTES,
        last_reason="Initialized in safe OFF state.",
        updated_at=_now_iso(),
    )
    rtdb.set(f"pump_controls/{farm_id}", initial.model_dump())
    return initial


def list_irrigation_history(farm_id: str, limit: int = 40) -> List[IrrigationEvent]:
    raw = rtdb.get(f"irrigation_history/{farm_id}") or {}
    if not isinstance(raw, dict):
        return []
    events = []
    for k, val in raw.items():
        if isinstance(val, dict):
            val.setdefault("id", k)
            events.append(IrrigationEvent(**val))
    events.sort(key=lambda e: e.started_at, reverse=True)
    return events[:limit]


def _close_active_run(
    farm_id: str,
    pump: PumpControlState,
    moisture_after: Optional[float],
    final_status: str,
    notes: str,
) -> Optional[IrrigationEvent]:
    if not pump.active_run_id:
        return None
    existing = rtdb.get(f"irrigation_history/{farm_id}/{pump.active_run_id}")
    if not isinstance(existing, dict):
        return None

    now_iso = _now_iso()
    try:
        start_dt = datetime.fromisoformat(existing["started_at"].replace("Z", "+00:00"))
        if start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)
        elapsed_min = max(0.2, round((datetime.now(timezone.utc) - start_dt).total_seconds() / 60.0, 2))
    except Exception:
        elapsed_min = 1.0

    liters = round(elapsed_min * FLOW_RATE_LITERS_PER_MIN, 1)
    updated = rtdb.patch(
        f"irrigation_history/{farm_id}/{pump.active_run_id}",
        {
            "duration_minutes": elapsed_min,
            "estimated_water_liters": liters,
            "moisture_after": round(moisture_after, 2) if moisture_after is not None else None,
            "status": final_status,
            "notes": notes,
            "ended_at": now_iso,
        },
    )
    updated.setdefault("id", pump.active_run_id)
    return IrrigationEvent(**updated)


def _start_run(
    farm: FarmProfile,
    pump: PumpControlState,
    trigger_source: str,
    moisture_before: float,
    safety_authorized: bool,
    notes: str,
) -> str:
    now_iso = _now_iso()
    event_dict = {
        "farm_id": farm.farm_id,
        "mode": pump.mode,
        "trigger_source": trigger_source,
        "action": "on",
        "pump_mode": "simulated" if pump.is_simulated else "hardware",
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
    return rtdb.push(f"irrigation_history/{farm.farm_id}", event_dict)


def set_pump_mode(farm_id: str, req: PumpModeRequest) -> PumpControlState:
    pump = get_pump_state(farm_id)
    now_iso = _now_iso()
    reason = (
        "Switched to MANUAL mode. Automatic irrigation logic will NOT override manual pump commands."
        if req.mode == "manual"
        else "Switched to AUTOMATIC mode. Resuming crop moisture threshold control."
    )
    updated = rtdb.patch(
        f"pump_controls/{farm_id}",
        {"mode": req.mode, "last_reason": reason, "updated_at": now_iso},
    )
    pump = PumpControlState(**updated)
    if req.mode == "auto":
        farm = get_farm_profile(farm_id)
        latest = get_latest_sensor(farm_id)
        pump = evaluate_automatic_pump_logic(farm, latest)
    return pump


def evaluate_automatic_pump_logic(
    farm: FarmProfile,
    latest: Optional[SensorReadingRecord],
) -> PumpControlState:
    """
    Automatic Irrigation & Safety Supervisor:
    - Enforces maximum runtime limit & ESP32 disconnection fail-safe in BOTH modes.
    - NEVER overrides manual mode commands for normal start/stop decisions.
    - In AUTO mode: turns ON pump if soil_moisture < farm.moisture_min_threshold,
      and turns OFF when soil_moisture >= farm.moisture_target.
    """
    pump = get_pump_state(farm.farm_id)
    conn = get_sensor_connection_status(farm, latest)
    now_iso = _now_iso()

    # Safety 1: Emergency stop active -> ensure pump stays OFF
    if pump.emergency_stop:
        if pump.pump_on:
            _close_active_run(
                farm.farm_id,
                pump,
                latest.soil_moisture if latest else None,
                "emergency_stopped",
                "Emergency STOP active.",
            )
            updated = rtdb.patch(
                f"pump_controls/{farm.farm_id}",
                {"pump_on": False, "active_run_id": None, "pump_started_at": None, "updated_at": now_iso},
            )
            return PumpControlState(**updated)
        return pump

    # Safety 2: ESP32 hardware disconnection check when not in simulation mode
    if not farm.simulation_enabled and not conn["connected"]:
        if pump.pump_on:
            _close_active_run(
                farm.farm_id,
                pump,
                latest.soil_moisture if latest else None,
                "completed",
                "Auto-stopped due to ESP32 sensor disconnection.",
            )
        updated = rtdb.patch(
            f"pump_controls/{farm.farm_id}",
            {
                "pump_on": False,
                "hardware_connected": False,
                "active_run_id": None,
                "pump_started_at": None,
                "last_reason": "ESP32 disconnected: physical pump locked OFF safely.",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    # Safety 3: Max runtime limit guard
    if pump.pump_on and pump.pump_started_at:
        try:
            start_dt = datetime.fromisoformat(pump.pump_started_at.replace("Z", "+00:00"))
            if start_dt.tzinfo is None:
                start_dt = start_dt.replace(tzinfo=timezone.utc)
            runtime_min = (datetime.now(timezone.utc) - start_dt).total_seconds() / 60.0
            if runtime_min >= pump.max_runtime_minutes:
                _close_active_run(
                    farm.farm_id,
                    pump,
                    latest.soil_moisture if latest else None,
                    "completed",
                    f"Safety max-runtime shutdown after {runtime_min:.1f} min.",
                )
                create_alert(
                    farm.farm_id,
                    "pump_runtime_exceeded",
                    "critical",
                    "Maximum Pump Runtime Shutdown",
                    f"Pump auto-stopped after reaching {pump.max_runtime_minutes} min safety runtime cap.",
                    "pump_runtime_minutes",
                    runtime_min,
                    float(pump.max_runtime_minutes),
                )
                updated = rtdb.patch(
                    f"pump_controls/{farm.farm_id}",
                    {
                        "pump_on": False,
                        "active_run_id": None,
                        "pump_started_at": None,
                        "last_reason": f"Safety timeout: pump shut down after {pump.max_runtime_minutes} min max runtime.",
                        "updated_at": now_iso,
                    },
                )
                return PumpControlState(**updated)
        except Exception:
            pass

    # Strict Mode Rule: NEVER override Manual Mode with automatic start/stop decisions
    if pump.mode == "manual" or not latest:
        return pump

    # Automatic Mode Threshold Control
    moisture = latest.soil_moisture
    is_sim = farm.simulation_enabled

    if not pump.pump_on and moisture < farm.moisture_min_threshold:
        # In physical hardware mode, never auto-start real relay without explicit safety authorization
        if not is_sim and not pump.safety_authorized:
            updated = rtdb.patch(
                f"pump_controls/{farm.farm_id}",
                {
                    "last_reason": (
                        f"Moisture {moisture:.1f}% below {farm.moisture_min_threshold:.1f}% threshold, "
                        "but physical pump awaits explicit safety authorization."
                    ),
                    "updated_at": now_iso,
                },
            )
            return PumpControlState(**updated)

        run_id = _start_run(
            farm,
            pump,
            trigger_source="auto_threshold",
            moisture_before=moisture,
            safety_authorized=True if is_sim else pump.safety_authorized,
            notes=f"Auto ON: Moisture {moisture:.1f}% < min {farm.moisture_min_threshold:.1f}% for {farm.current_crop}.",
        )
        updated = rtdb.patch(
            f"pump_controls/{farm.farm_id}",
            {
                "pump_on": True,
                "is_simulated": is_sim,
                "active_run_id": run_id,
                "pump_started_at": now_iso,
                "last_reason": f"Auto ON: Soil moisture ({moisture:.1f}%) fell below {farm.moisture_min_threshold:.1f}%.",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    if pump.pump_on and moisture >= farm.moisture_target:
        _close_active_run(
            farm.farm_id,
            pump,
            moisture,
            "completed",
            f"Auto OFF: Target soil moisture ({farm.moisture_target:.1f}%) reached at {moisture:.1f}%.",
        )
        updated = rtdb.patch(
            f"pump_controls/{farm.farm_id}",
            {
                "pump_on": False,
                "active_run_id": None,
                "pump_started_at": None,
                "last_reason": f"Auto OFF: Target moisture {farm.moisture_target:.1f}% reached ({moisture:.1f}%).",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    return pump


def execute_manual_or_emergency_command(farm_id: str, req: PumpCommandRequest) -> PumpControlState:
    farm = get_farm_profile(farm_id)
    pump = get_pump_state(farm_id)
    latest = get_latest_sensor(farm_id)
    moisture = latest.soil_moisture if latest else 45.0
    now_iso = _now_iso()

    if req.action == "emergency_stop":
        if pump.pump_on:
            _close_active_run(
                farm_id,
                pump,
                moisture,
                "emergency_stopped",
                req.notes or f"EMERGENCY STOP triggered by {req.operator_email}.",
            )
        else:
            rtdb.push(
                f"irrigation_history/{farm_id}",
                {
                    "farm_id": farm_id,
                    "mode": pump.mode,
                    "trigger_source": "emergency_stop",
                    "action": "emergency_stop",
                    "pump_mode": "simulated" if farm.simulation_enabled else "hardware",
                    "safety_authorized": True,
                    "duration_minutes": 0.0,
                    "estimated_water_liters": 0.0,
                    "moisture_before": moisture,
                    "moisture_after": moisture,
                    "status": "emergency_stopped",
                    "notes": req.notes or f"Emergency STOP latched by {req.operator_email}.",
                    "started_at": now_iso,
                    "ended_at": now_iso,
                },
            )
        updated = rtdb.patch(
            f"pump_controls/{farm_id}",
            {
                "pump_on": False,
                "emergency_stop": True,
                "safety_authorized": False,
                "active_run_id": None,
                "pump_started_at": None,
                "last_reason": f"EMERGENCY STOP latched by {req.operator_email}. Reset required before restart.",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    if req.action == "reset_emergency":
        updated = rtdb.patch(
            f"pump_controls/{farm_id}",
            {
                "emergency_stop": False,
                "last_reason": f"Emergency lock cleared by {req.operator_email}. Pump remains OFF.",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    if req.action == "off":
        if pump.pump_on:
            _close_active_run(
                farm_id,
                pump,
                moisture,
                "completed",
                req.notes or f"Manual Pump OFF by {req.operator_email}.",
            )
        updated = rtdb.patch(
            f"pump_controls/{farm_id}",
            {
                "mode": "manual",
                "pump_on": False,
                "active_run_id": None,
                "pump_started_at": None,
                "last_reason": f"Manual OFF by {req.operator_email}.",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    # ── req.action == "on" (Explicit Safety Gate) ────────────────────────────
    if pump.emergency_stop:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Emergency STOP is active. Clear the emergency lock before turning ON the pump.",
        )

    if not req.user_authorized or req.safety_code.strip() != settings.PUMP_SAFETY_CODE:
        rtdb.push(
            f"irrigation_history/{farm_id}",
            {
                "farm_id": farm_id,
                "mode": pump.mode,
                "trigger_source": "manual_blocked",
                "action": "on",
                "pump_mode": "simulated" if farm.simulation_enabled else "hardware",
                "safety_authorized": False,
                "duration_minutes": 0.0,
                "estimated_water_liters": 0.0,
                "moisture_before": moisture,
                "moisture_after": moisture,
                "status": "blocked",
                "notes": "Blocked: missing user authorization or invalid safety code.",
                "started_at": now_iso,
                "ended_at": now_iso,
            },
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Authorization required: confirm user authorization and enter safety code '{settings.PUMP_SAFETY_CODE}'.",
        )

    if not farm.simulation_enabled:
        conn = get_sensor_connection_status(farm, latest)
        if not conn["connected"]:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="ESP32 hardware node is disconnected. Physical pump activation blocked for safety.",
            )

    if pump.pump_on:
        updated = rtdb.patch(
            f"pump_controls/{farm_id}",
            {
                "mode": "manual",
                "safety_authorized": True,
                "last_reason": f"Manual ON override locked by {req.operator_email}; Auto mode disabled.",
                "updated_at": now_iso,
            },
        )
        return PumpControlState(**updated)

    is_sim = farm.simulation_enabled
    run_id = _start_run(
        farm,
        pump,
        trigger_source="manual_authorized",
        moisture_before=moisture,
        safety_authorized=True,
        notes=req.notes or f"Manual ON authorized by {req.operator_email}.",
    )
    updated = rtdb.patch(
        f"pump_controls/{farm_id}",
        {
            "mode": "manual",
            "pump_on": True,
            "is_simulated": is_sim,
            "safety_authorized": True,
            "active_run_id": run_id,
            "pump_started_at": now_iso,
            "last_reason": f"Manual ON ({'SIMULATED' if is_sim else 'HARDWARE'}) authorized by {req.operator_email}.",
            "updated_at": now_iso,
        },
    )
    return PumpControlState(**updated)
