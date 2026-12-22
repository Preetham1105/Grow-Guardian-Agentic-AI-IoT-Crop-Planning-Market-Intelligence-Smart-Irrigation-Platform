from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_farm
from app.core.database import get_db
from app.models.entities import AgentDecision, Alert, Farm, SensorReading, User
from app.schemas.agent import AgentDecisionOut
from app.schemas.alert import AlertOut
from app.schemas.farm import FarmCreate, FarmOut, FarmUpdate
from app.schemas.iot import SensorReadingOut
from app.services.iot_service import generate_simulated_reading, get_latest_reading
from app.services.irrigation_service import compute_irrigation_plan
from app.services.weather_service import get_weather_for_location


router = APIRouter(prefix="/api/farms", tags=["Farms"])


@router.get("", response_model=List[FarmOut])
def list_farms(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    farms = db.query(Farm).filter(Farm.owner_id == current_user.id).order_by(Farm.id).all()
    if not farms and current_user.role == "agronomist":
        farms = db.query(Farm).order_by(Farm.id).all()
    return farms


@router.post("", response_model=FarmOut, status_code=status.HTTP_201_CREATED)
def create_farm(
    payload: FarmCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    farm = Farm(
        owner_id=current_user.id,
        name=payload.name.strip(),
        location_name=payload.location_name.strip(),
        latitude=payload.latitude,
        longitude=payload.longitude,
        area_hectares=payload.area_hectares,
        soil_type=payload.soil_type.strip(),
        current_crop=payload.current_crop.strip().lower(),
        water_tank_capacity_liters=payload.water_tank_capacity_liters,
        water_available_liters=min(payload.water_available_liters, payload.water_tank_capacity_liters),
    )
    db.add(farm)
    db.commit()
    db.refresh(farm)
    generate_simulated_reading(db, farm)
    return farm


@router.get("/{farm_id}", response_model=FarmOut)
def get_farm(farm: Farm = Depends(get_owned_farm)):
    return farm


@router.patch("/{farm_id}", response_model=FarmOut)
def update_farm(
    payload: FarmUpdate,
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if key == "current_crop" and isinstance(value, str):
            value = value.strip().lower()
        setattr(farm, key, value)
    if farm.water_available_liters > farm.water_tank_capacity_liters:
        farm.water_available_liters = farm.water_tank_capacity_liters
    db.commit()
    db.refresh(farm)
    return farm


@router.get("/{farm_id}/overview")
async def get_farm_overview(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    latest: SensorReading | None = get_latest_reading(db, farm.id)
    if not latest and farm.simulation_enabled:
        latest = generate_simulated_reading(db, farm)

    weather = await get_weather_for_location(farm.location_name, farm.latitude, farm.longitude)
    irrigation_plan = compute_irrigation_plan(farm, latest, weather)

    active_alerts = (
        db.query(Alert)
        .filter(Alert.farm_id == farm.id, Alert.is_acknowledged == False)  # noqa: E712
        .order_by(desc(Alert.created_at))
        .limit(10)
        .all()
    )
    latest_decision = (
        db.query(AgentDecision)
        .filter(AgentDecision.farm_id == farm.id)
        .order_by(desc(AgentDecision.created_at))
        .first()
    )

    return {
        "farm": FarmOut.model_validate(farm),
        "latest_sensor": SensorReadingOut.model_validate(latest) if latest else None,
        "weather": weather,
        "irrigation_plan": irrigation_plan,
        "active_alerts": [AlertOut.model_validate(a) for a in active_alerts],
        "latest_agent_decision": AgentDecisionOut.model_validate(latest_decision) if latest_decision else None,
    }
