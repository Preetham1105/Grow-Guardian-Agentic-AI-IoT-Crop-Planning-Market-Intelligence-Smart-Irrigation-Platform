from fastapi import APIRouter, Header, HTTPException, Query, status

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import SensorIngestPayload
from app.services.alert_service import evaluate_sensor_and_system_alerts
from app.services.iot_service import (
    generate_simulated_sensor_reading,
    get_farm_profile,
    get_latest_sensor,
    get_sensor_connection_status,
    get_sensor_history,
    ingest_sensor_reading,
)
from app.services.pump_service import evaluate_automatic_pump_logic, get_pump_state


router = APIRouter(prefix="/api/sensors", tags=["IoT Sensors"])


@router.post("/ingest", status_code=status.HTTP_201_CREATED)
def ingest_esp32(
    payload: SensorIngestPayload,
    x_device_token: str | None = Header(default=None),
):
    if not x_device_token or x_device_token != settings.ESP32_DEVICE_TOKEN:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Device-Token header.",
        )

    reading = ingest_sensor_reading(payload)
    farm = get_farm_profile(payload.farm_id)
    pump = evaluate_automatic_pump_logic(farm, reading)
    alerts = evaluate_sensor_and_system_alerts(farm, reading, pump)
    return {
        "reading": reading.model_dump(),
        "pump": pump.model_dump(),
        "alerts_triggered": [a.model_dump() for a in alerts],
    }


@router.get("/latest")
def latest_sensors(farm_id: str = Query(default="farm-mandya-01")):
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    if not latest and farm.simulation_enabled:
        latest = generate_simulated_sensor_reading(farm_id)
    conn = get_sensor_connection_status(farm, latest)
    return {
        "reading": latest.model_dump() if latest else None,
        "connection_status": conn,
    }


@router.get("/history")
def sensor_history(
    farm_id: str = Query(default="farm-mandya-01"),
    limit: int = Query(default=48, ge=1, le=200),
):
    rows = get_sensor_history(farm_id, limit=limit)
    return {"farm_id": farm_id, "count": len(rows), "readings": [r.model_dump() for r in rows]}


@router.post("/simulate-tick", status_code=status.HTTP_201_CREATED)
def simulate_tick(farm_id: str = Query(default="farm-mandya-01")):
    farm = get_farm_profile(farm_id)
    if not farm.simulation_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Simulation mode is disabled for this farm.",
        )
    reading = generate_simulated_sensor_reading(farm_id)
    pump = evaluate_automatic_pump_logic(farm, reading)
    alerts = evaluate_sensor_and_system_alerts(farm, reading, pump)
    return {
        "reading": reading.model_dump(),
        "pump": pump.model_dump(),
        "alerts_triggered": [a.model_dump() for a in alerts],
    }


@router.post("/simulation-mode")
def set_simulation_mode(
    enabled: bool = Query(...),
    farm_id: str = Query(default="farm-mandya-01"),
):
    rtdb.patch(f"farms/{farm_id}", {"simulation_enabled": enabled})
    rtdb.patch(
        f"pump_controls/{farm_id}",
        {"is_simulated": enabled, "hardware_connected": not enabled},
    )
    return {"farm_id": farm_id, "simulation_enabled": enabled}
