from fastapi import APIRouter, Header, HTTPException, Query, status

from app.core.config import settings
from app.schemas.models import PumpCommandRequest, PumpModeRequest
from app.services.iot_service import get_farm_profile, get_latest_sensor, get_sensor_connection_status
from app.services.pump_service import (
    evaluate_automatic_pump_logic,
    execute_manual_or_emergency_command,
    get_pump_state,
    list_irrigation_history,
    set_pump_mode,
)


router = APIRouter(prefix="/api/pump", tags=["Smart Water Pump Control"])


@router.get("/status")
def pump_status(farm_id: str = Query(default="farm-mandya-01")):
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    pump = evaluate_automatic_pump_logic(farm, latest)
    conn = get_sensor_connection_status(farm, latest)
    history = list_irrigation_history(farm_id, limit=30)
    return {
        "pump": pump.model_dump(),
        "farm": farm.model_dump(),
        "latest_sensor": latest.model_dump() if latest else None,
        "connection_status": conn,
        "history": [h.model_dump() for h in history],
    }


@router.post("/mode")
def switch_mode(payload: PumpModeRequest, farm_id: str = Query(default="farm-mandya-01")):
    pump = set_pump_mode(farm_id, payload)
    return {"pump": pump.model_dump()}


@router.post("/command")
def send_pump_command(payload: PumpCommandRequest, farm_id: str = Query(default="farm-mandya-01")):
    pump = execute_manual_or_emergency_command(farm_id, payload)
    return {"pump": pump.model_dump()}


@router.get("/esp32-command")
def esp32_relay_poll(
    farm_id: str = Query(default="farm-mandya-01"),
    x_device_token: str | None = Header(default=None),
):
    """
    Polled by ESP32 relay node. Returns physical relay authorization ONLY when:
    - pump_on == True
    - safety_authorized == True
    - emergency_stop == False
    - sensor connection healthy (not disconnected)
    """
    if not x_device_token or x_device_token != settings.ESP32_DEVICE_TOKEN:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid device token.")

    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    pump = evaluate_automatic_pump_logic(farm, latest)
    conn = get_sensor_connection_status(farm, latest)

    relay_allowed = bool(
        pump.pump_on
        and pump.safety_authorized
        and not pump.emergency_stop
        and (farm.simulation_enabled or conn["connected"])
    )
    return {
        "farm_id": farm_id,
        "mode": pump.mode,
        "pump_on": pump.pump_on,
        "safety_authorized": pump.safety_authorized,
        "emergency_stop": pump.emergency_stop,
        "relay_energize": relay_allowed,
        "max_runtime_minutes": pump.max_runtime_minutes,
    }
