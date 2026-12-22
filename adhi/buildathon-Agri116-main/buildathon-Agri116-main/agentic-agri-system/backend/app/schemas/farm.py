from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


class FarmCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    location_name: str = Field(default="Mysuru, India", max_length=120)
    latitude: float = Field(default=12.2958, ge=-90.0, le=90.0)
    longitude: float = Field(default=76.6394, ge=-180.0, le=180.0)
    area_hectares: float = Field(default=2.5, gt=0.0, le=10000.0)
    soil_type: str = Field(default="Loamy", max_length=60)
    current_crop: str = Field(default="rice", max_length=80)
    water_tank_capacity_liters: float = Field(default=10000.0, gt=0.0)
    water_available_liters: float = Field(default=7200.0, ge=0.0)


class FarmUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    location_name: Optional[str] = Field(default=None, max_length=120)
    latitude: Optional[float] = Field(default=None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(default=None, ge=-180.0, le=180.0)
    area_hectares: Optional[float] = Field(default=None, gt=0.0, le=10000.0)
    soil_type: Optional[str] = Field(default=None, max_length=60)
    current_crop: Optional[str] = Field(default=None, max_length=80)
    water_tank_capacity_liters: Optional[float] = Field(default=None, gt=0.0)
    water_available_liters: Optional[float] = Field(default=None, ge=0.0)
    moisture_min_threshold: Optional[float] = Field(default=None, ge=5.0, le=90.0)
    moisture_max_threshold: Optional[float] = Field(default=None, ge=10.0, le=100.0)
    temp_max_threshold: Optional[float] = Field(default=None, ge=10.0, le=55.0)
    ph_min_threshold: Optional[float] = Field(default=None, ge=3.0, le=9.0)
    ph_max_threshold: Optional[float] = Field(default=None, ge=4.0, le=10.0)
    simulation_enabled: Optional[bool] = None
    esp32_device_id: Optional[str] = Field(default=None, max_length=80)


class FarmOut(BaseModel):
    id: int
    owner_id: int
    name: str
    location_name: str
    latitude: float
    longitude: float
    area_hectares: float
    soil_type: str
    current_crop: str
    water_tank_capacity_liters: float
    water_available_liters: float
    moisture_min_threshold: float
    moisture_max_threshold: float
    temp_max_threshold: float
    ph_min_threshold: float
    ph_max_threshold: float
    simulation_enabled: bool
    pump_safety_armed: bool
    pump_active: bool
    pump_authorized_until: Optional[datetime]
    esp32_device_id: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
