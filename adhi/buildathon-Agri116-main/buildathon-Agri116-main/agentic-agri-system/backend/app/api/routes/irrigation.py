from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_farm, verify_esp32_token
from app.core.database import get_db
from app.models.entities import Farm, IrrigationHistory, User
from app.schemas.irrigation import (
    IrrigationAuthorizeRequest,
    IrrigationHistoryOut,
    IrrigationPlanOut,
    PumpSafetyArmRequest,
)
from app.services.iot_service import get_latest_reading
from app.services.irrigation_service import (
    compute_irrigation_plan,
    execute_authorized_pump_action,
    set_pump_safety_arm,
)
from app.services.weather_service import get_weather_for_location


router = APIRouter(prefix="/api/irrigation", tags=["Smart Irrigation"])


@router.get("/{farm_id}/plan", response_model=IrrigationPlanOut)
async def get_irrigation_plan(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    latest = get_latest_reading(db, farm.id)
    weather = await get_weather_for_location(farm.location_name, farm.latitude, farm.longitude)
    return compute_irrigation_plan(farm, latest, weather)


@router.post("/{farm_id}/safety-arm")
def arm_or_disarm_safety(
    payload: PumpSafetyArmRequest,
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    updated = set_pump_safety_arm(db, farm, payload.armed)
    return {
        "farm_id": updated.id,
        "pump_safety_armed": updated.pump_safety_armed,
        "pump_active": updated.pump_active,
    }


@router.post("/{farm_id}/authorize", response_model=IrrigationHistoryOut)
def authorize_pump(
    payload: IrrigationAuthorizeRequest,
    farm: Farm = Depends(get_owned_farm),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    latest = get_latest_reading(db, farm.id)
    return execute_authorized_pump_action(db, farm, current_user, latest, payload)


@router.get("/{farm_id}/history", response_model=List[IrrigationHistoryOut])
def irrigation_history(
    limit: int = Query(default=30, ge=1, le=200),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    return (
        db.query(IrrigationHistory)
        .filter(IrrigationHistory.farm_id == farm.id)
        .order_by(desc(IrrigationHistory.started_at))
        .limit(limit)
        .all()
    )


@router.get("/{farm_id}/device-command")
def esp32_pump_command(
    farm_id: int,
    _device_token: str = Depends(verify_esp32_token),
    db: Session = Depends(get_db),
):
    """
    Endpoint polled by ESP32 relay controller.
    Hardware relay may ONLY energize when BOTH pump_safety_armed and pump_authorized are True
    and pump_authorized_until has not expired.
    """
    farm = db.query(Farm).filter(Farm.id == farm_id).first()
    if not farm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")

    now = datetime.now(timezone.utc)
    if farm.pump_active and farm.pump_authorized_until:
        auth_until = farm.pump_authorized_until
        if auth_until.tzinfo is None:
            auth_until = auth_until.replace(tzinfo=timezone.utc)
        if now > auth_until:
            farm.pump_active = False
            farm.pump_authorized_until = None
            db.commit()

    authorized = bool(farm.pump_active and farm.pump_safety_armed)
    return {
        "farm_id": farm.id,
        "pump_safety_armed": farm.pump_safety_armed,
        "pump_authorized": authorized,
        "authorized_until": farm.pump_authorized_until.isoformat() if farm.pump_authorized_until else None,
    }
