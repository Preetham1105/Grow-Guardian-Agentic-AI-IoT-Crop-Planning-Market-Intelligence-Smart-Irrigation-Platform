from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class IrrigationPlanOut(BaseModel):
    farm_id: int
    current_crop: str
    measured_soil_moisture: float
    moisture_min_threshold: float
    moisture_target: float
    irrigation_needed: bool
    recommended_duration_minutes: int
    estimated_water_liters: float
    water_available_liters: float
    pump_active: bool
    pump_safety_armed: bool
    rain_delay_recommended: bool
    reason: str
    data_type_note: str = "Soil moisture is measured; duration & volume are estimated."


class PumpSafetyArmRequest(BaseModel):
    armed: bool


class IrrigationAuthorizeRequest(BaseModel):
    action: str = Field(pattern="^(start|stop)$")
    duration_minutes: int = Field(default=15, ge=1, le=180)
    user_authorized: bool = Field(default=False)
    safety_code: str = Field(default="", max_length=64)
    trigger_source: str = Field(default="manual_authorized")
    notes: str = Field(default="", max_length=300)


class IrrigationHistoryOut(BaseModel):
    id: int
    farm_id: int
    authorized_by_user_id: Optional[int]
    trigger_source: str
    recommended_duration_minutes: int
    actual_duration_minutes: int
    estimated_water_liters: float
    soil_moisture_before: float
    soil_moisture_after: Optional[float]
    pump_status: str
    pump_mode: str
    safety_verified: bool
    notes: str
    started_at: datetime
    ended_at: Optional[datetime]

    model_config = {"from_attributes": True}
