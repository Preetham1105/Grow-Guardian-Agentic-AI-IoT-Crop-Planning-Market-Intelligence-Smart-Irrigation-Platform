from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import Farm, IrrigationHistory, SensorReading, User
from app.schemas.irrigation import IrrigationAuthorizeRequest, IrrigationPlanOut
from app.schemas.weather import WeatherResponse


# Crop-specific target soil moisture (%)
CROP_TARGET_MOISTURE = {
    "rice": 68.0,
    "maize": 52.0,
    "cotton": 48.0,
    "chickpea": 40.0,
    "kidneybeans": 50.0,
    "pigeonpeas": 44.0,
    "mothbeans": 38.0,
    "mungbean": 48.0,
    "blackgram": 48.0,
    "lentil": 42.0,
    "pomegranate": 45.0,
    "banana": 62.0,
    "mango": 48.0,
    "grapes": 46.0,
    "watermelon": 55.0,
    "muskmelon": 54.0,
    "apple": 52.0,
    "orange": 50.0,
    "papaya": 56.0,
    "coconut": 58.0,
    "jute": 64.0,
    "coffee": 56.0,
}

# Simulated pump discharge rate: liters per minute per hectare scaled cleanly
BASE_FLOW_LPM_PER_HECTARE = 18.0


def compute_irrigation_plan(
    farm: Farm,
    latest_reading: Optional[SensorReading],
    weather: Optional[WeatherResponse] = None,
) -> IrrigationPlanOut:
    measured_moisture = latest_reading.soil_moisture if latest_reading else 45.0
    crop_key = farm.current_crop.lower().strip()
    crop_target = CROP_TARGET_MOISTURE.get(crop_key, (farm.moisture_min_threshold + farm.moisture_max_threshold) / 2.0)
    moisture_target = max(farm.moisture_min_threshold + 10.0, min(farm.moisture_max_threshold, crop_target))

    rain_delay = False
    if weather:
        upcoming_rain_48h = sum(day.precipitation_mm for day in weather.forecast[:2])
        max_prob = max((day.precipitation_probability_pct for day in weather.forecast[:2]), default=0.0)
        if weather.rainfall_mm >= 4.0 or upcoming_rain_48h >= 12.0 or max_prob >= 75.0:
            rain_delay = True

    deficit = max(0.0, moisture_target - measured_moisture)
    needs_irrigation = measured_moisture < farm.moisture_min_threshold or (
        deficit >= 8.0 and not rain_delay
    )

    if rain_delay and measured_moisture >= max(20.0, farm.moisture_min_threshold - 8.0):
        needs_irrigation = False

    if needs_irrigation:
        # Estimate minutes to restore deficit (~1.2% moisture recovery per minute of drip run)
        recommended_minutes = int(max(5, min(90, round(deficit * 1.4))))
        flow_lpm = BASE_FLOW_LPM_PER_HECTARE * max(0.5, farm.area_hectares)
        estimated_liters = round(min(farm.water_available_liters, recommended_minutes * flow_lpm), 1)
        reason = (
            f"Measured moisture ({measured_moisture:.1f}%) is below target ({moisture_target:.1f}%) for "
            f"{farm.current_crop}. Precision drip run of {recommended_minutes} min (~{estimated_liters:.0f} L) advised."
        )
    else:
        recommended_minutes = 0
        estimated_liters = 0.0
        if rain_delay:
            reason = (
                f"Moisture at {measured_moisture:.1f}%. Irrigation deferred due to forecasted rainfall — "
                "preserving water reserves."
            )
        else:
            reason = (
                f"Measured moisture ({measured_moisture:.1f}%) is within optimal range for {farm.current_crop}; "
                "no irrigation required."
            )

    return IrrigationPlanOut(
        farm_id=farm.id,
        current_crop=farm.current_crop,
        measured_soil_moisture=round(measured_moisture, 2),
        moisture_min_threshold=farm.moisture_min_threshold,
        moisture_target=round(moisture_target, 2),
        irrigation_needed=needs_irrigation,
        recommended_duration_minutes=recommended_minutes,
        estimated_water_liters=estimated_liters,
        water_available_liters=round(farm.water_available_liters, 1),
        pump_active=farm.pump_active,
        pump_safety_armed=farm.pump_safety_armed,
        rain_delay_recommended=rain_delay,
        reason=reason,
    )


def set_pump_safety_arm(db: Session, farm: Farm, armed: bool) -> Farm:
    farm.pump_safety_armed = armed
    if not armed and farm.pump_active:
        # Disarming safety switch immediately shuts down active pump
        farm.pump_active = False
        farm.pump_authorized_until = None
    db.commit()
    db.refresh(farm)
    return farm


def execute_authorized_pump_action(
    db: Session,
    farm: Farm,
    user: User,
    latest_reading: Optional[SensorReading],
    req: IrrigationAuthorizeRequest,
) -> IrrigationHistory:
    """
    Safety-critical pump authorization gate:
    1. Stopping pump is always allowed immediately.
    2. Starting pump REQUIRES:
       - farm.pump_safety_armed == True
       - req.user_authorized == True
       - req.safety_code == settings.PUMP_SAFETY_CODE
       - sufficient water in reservoir
       - moisture below safety flood cap (90%)
    """
    moisture_before = latest_reading.soil_moisture if latest_reading else 45.0

    if req.action == "stop":
        farm.pump_active = False
        farm.pump_authorized_until = None
        active_log = (
            db.query(IrrigationHistory)
            .filter(IrrigationHistory.farm_id == farm.id, IrrigationHistory.pump_status == "running")
            .order_by(desc(IrrigationHistory.started_at))
            .first()
        )
        if active_log:
            active_log.pump_status = "completed"
            active_log.soil_moisture_after = round(moisture_before, 2)
            active_log.ended_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(active_log)
            return active_log

        log = IrrigationHistory(
            farm_id=farm.id,
            authorized_by_user_id=user.id,
            trigger_source=req.trigger_source,
            recommended_duration_minutes=0,
            actual_duration_minutes=0,
            estimated_water_liters=0.0,
            soil_moisture_before=round(moisture_before, 2),
            soil_moisture_after=round(moisture_before, 2),
            pump_status="completed",
            pump_mode="simulated",
            safety_verified=True,
            notes=req.notes or "Pump manually stopped by authorized operator.",
            ended_at=datetime.now(timezone.utc),
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    # ── Start Pump Safety Checks ─────────────────────────────────────────────
    if not farm.pump_safety_armed:
        _record_blocked_attempt(db, farm, user, moisture_before, req, "Blocked: Hardware safety interlock is DISARMED.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Safety Interlock Blocked: Arm the Pump Safety Interlock before authorizing irrigation.",
        )

    if not req.user_authorized:
        _record_blocked_attempt(db, farm, user, moisture_before, req, "Blocked: Explicit user authorization flag is false.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authorization Required: Explicit user confirmation is mandatory before starting any pump.",
        )

    if req.safety_code.strip() != settings.PUMP_SAFETY_CODE:
        _record_blocked_attempt(db, farm, user, moisture_before, req, "Blocked: Invalid safety confirmation code.")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Invalid Safety Code: Enter the exact safety confirmation code ({settings.PUMP_SAFETY_CODE}).",
        )

    if moisture_before >= 88.0:
        _record_blocked_attempt(db, farm, user, moisture_before, req, "Blocked: Soil already near saturation (>=88%).")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Safety Cutoff: Soil moisture is already >= 88%. Irrigation blocked to prevent root waterlogging.",
        )

    flow_lpm = BASE_FLOW_LPM_PER_HECTARE * max(0.5, farm.area_hectares)
    estimated_liters = round(req.duration_minutes * flow_lpm, 1)

    if farm.water_available_liters < min(50.0, estimated_liters * 0.25):
        _record_blocked_attempt(db, farm, user, moisture_before, req, "Blocked: Insufficient reservoir water level.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dry-Run Protection: Water reservoir level is too low to run the pump safely.",
        )

    actual_liters = round(min(estimated_liters, farm.water_available_liters), 1)

    # Simulated pump activation: update state & record simulated moisture gain
    farm.pump_active = True
    farm.pump_authorized_until = datetime.now(timezone.utc) + timedelta(minutes=req.duration_minutes)

    moisture_gain = min(22.0, req.duration_minutes * 0.65)
    projected_after = round(min(85.0, moisture_before + moisture_gain), 2)

    log = IrrigationHistory(
        farm_id=farm.id,
        authorized_by_user_id=user.id,
        trigger_source=req.trigger_source,
        recommended_duration_minutes=req.duration_minutes,
        actual_duration_minutes=req.duration_minutes,
        estimated_water_liters=actual_liters,
        soil_moisture_before=round(moisture_before, 2),
        soil_moisture_after=projected_after,
        pump_status="running",
        pump_mode="simulated",
        safety_verified=True,
        notes=req.notes or f"Safety-verified simulated irrigation authorized by {user.email}.",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def _record_blocked_attempt(
    db: Session,
    farm: Farm,
    user: User,
    moisture_before: float,
    req: IrrigationAuthorizeRequest,
    reason: str,
) -> None:
    blocked_log = IrrigationHistory(
        farm_id=farm.id,
        authorized_by_user_id=user.id,
        trigger_source=req.trigger_source,
        recommended_duration_minutes=req.duration_minutes,
        actual_duration_minutes=0,
        estimated_water_liters=0.0,
        soil_moisture_before=round(moisture_before, 2),
        soil_moisture_after=round(moisture_before, 2),
        pump_status="blocked",
        pump_mode="simulated",
        safety_verified=False,
        notes=reason,
        ended_at=datetime.now(timezone.utc),
    )
    db.add(blocked_log)
    db.commit()
