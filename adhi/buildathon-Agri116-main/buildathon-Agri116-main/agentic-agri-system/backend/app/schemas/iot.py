from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, model_validator


class SensorIngestPayload(BaseModel):
    farm_id: int = Field(gt=0)
    device_id: str = Field(default="esp32-node-01", min_length=2, max_length=80)
    soil_moisture: float = Field(ge=0.0, le=100.0, description="Volumetric soil moisture %")
    temperature: float = Field(ge=-20.0, le=70.0, description="Ambient temperature °C (DHT22)")
    humidity: float = Field(ge=0.0, le=100.0, description="Relative humidity % (DHT22)")
    soil_ph: float = Field(ge=0.0, le=14.0, description="Soil pH reading")
    light_intensity: float = Field(ge=0.0, le=200000.0, description="Ambient illuminance in lux")
    nitrogen: float = Field(default=75.0, ge=0.0, le=300.0, description="Estimated or probe N mg/kg")
    phosphorus: float = Field(default=42.0, ge=0.0, le=300.0, description="Estimated or probe P mg/kg")
    potassium: float = Field(default=40.0, ge=0.0, le=350.0, description="Estimated or probe K mg/kg")
    rainfall_mm: float = Field(default=0.0, ge=0.0, le=1000.0, description="Rainfall mm")
    water_available_liters: Optional[float] = Field(default=None, ge=0.0)
    source: str = Field(default="esp32", pattern="^(esp32|simulation|manual)$")

    @model_validator(mode="after")
    def validate_physical_plausibility(self):
        # Reject impossible sensor short-circuit states such as all zeros across every physical probe
        if (
            self.soil_moisture == 0.0
            and self.temperature == 0.0
            and self.humidity == 0.0
            and self.soil_ph == 0.0
        ):
            raise ValueError("Sensor frame rejected: all primary probe readings are zero (possible hardware disconnect).")
        return self


class SensorReadingOut(BaseModel):
    id: int
    farm_id: int
    soil_moisture: float
    temperature: float
    humidity: float
    soil_ph: float
    light_intensity: float
    nitrogen: float
    phosphorus: float
    potassium: float
    rainfall_mm: float
    water_available_liters: float
    source: str
    data_type: str
    device_id: str
    recorded_at: datetime

    model_config = {"from_attributes": True}


class SimulatorToggleRequest(BaseModel):
    enabled: bool
