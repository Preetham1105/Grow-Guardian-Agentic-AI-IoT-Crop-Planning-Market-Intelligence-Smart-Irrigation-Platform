from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_owned_farm, verify_esp32_token
from app.core.database import get_db
from app.models.entities import Farm
from app.schemas.iot import SensorIngestPayload, SensorReadingOut, SimulatorToggleRequest
from app.services.iot_service import (
    generate_simulated_reading,
    get_latest_reading,
    get_reading_history,
    ingest_sensor_reading,
)


router = APIRouter(prefix="/api/sensors", tags=["IoT Sensors"])


@router.post("/ingest", response_model=SensorReadingOut, status_code=status.HTTP_201_CREATED)
def ingest_esp32_telemetry(
    payload: SensorIngestPayload,
    _device_token: str = Depends(verify_esp32_token),
    db: Session = Depends(get_db),
):
    """Receive live sensor telemetry from ESP32 microcontroller with schema & physical validation."""
    farm = db.query(Farm).filter(Farm.id == payload.farm_id).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target farm_id not found.")
    return ingest_sensor_reading(db, farm, payload)


@router.get("/{farm_id}/latest", response_model=SensorReadingOut)
def latest_sensor_reading(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    reading = get_latest_reading(db, farm.id)
    if not reading:
        if farm.simulation_enabled:
            reading = generate_simulated_reading(db, farm)
        else:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No sensor readings recorded yet and simulation mode is disabled.",
            )
    return reading


@router.get("/{farm_id}/history", response_model=List[SensorReadingOut])
def sensor_history(
    limit: int = Query(default=48, ge=1, le=500),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    return get_reading_history(db, farm.id, limit=limit)


@router.post("/{farm_id}/simulate-tick", response_model=SensorReadingOut, status_code=status.HTTP_201_CREATED)
def trigger_simulation_tick(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    if not farm.simulation_enabled:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="IoT simulation mode is disabled for this farm. Enable simulation mode first.",
        )
    return generate_simulated_reading(db, farm)


@router.post("/{farm_id}/simulator")
def toggle_simulation_mode(
    payload: SimulatorToggleRequest,
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    farm.simulation_enabled = payload.enabled
    db.commit()
    db.refresh(farm)
    return {"farm_id": farm.id, "simulation_enabled": farm.simulation_enabled}
