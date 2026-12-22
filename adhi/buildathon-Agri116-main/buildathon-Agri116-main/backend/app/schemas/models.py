from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


class FarmProfile(BaseModel):
    farmId: str = "farm-mandya-01"
    name: str = "Grow Guardian Mandya Plot"
    location: str = "Mandya, Karnataka"
    state: str = "Karnataka"
    district: str = "Mandya"
    preferredMarket: str = "Mandya"
    areaHectares: float = Field(default=2.0, gt=0.0, le=5000.0)
    soilType: str = "Red Sandy Loam"
    currentCrop: str = "Tomato"
    waterAvailability: str = Field(default="Medium", pattern="^(Low|Medium|High)$")
    moistureMinThreshold: float = Field(default=40.0, ge=5.0, le=90.0)
    moistureTarget: float = Field(default=65.0, ge=15.0, le=95.0)
    tempMaxThreshold: float = Field(default=35.0, ge=10.0, le=55.0)
    phMinThreshold: float = Field(default=5.8, ge=3.5, le=9.0)
    phMaxThreshold: float = Field(default=7.5, ge=4.0, le=10.0)
    simulationEnabled: bool = True
    esp32DeviceId: str = "esp32-gg-01"


class FarmSettingsUpdate(BaseModel):
    name: Optional[str] = None
    location: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    preferredMarket: Optional[str] = None
    areaHectares: Optional[float] = Field(default=None, gt=0.0, le=5000.0)
    soilType: Optional[str] = None
    currentCrop: Optional[str] = None
    waterAvailability: Optional[str] = Field(default=None, pattern="^(Low|Medium|High)$")
    moistureMinThreshold: Optional[float] = Field(default=None, ge=5.0, le=90.0)
    moistureTarget: Optional[float] = Field(default=None, ge=15.0, le=95.0)
    tempMaxThreshold: Optional[float] = Field(default=None, ge=10.0, le=55.0)
    phMinThreshold: Optional[float] = Field(default=None, ge=3.5, le=9.0)
    phMaxThreshold: Optional[float] = Field(default=None, ge=4.0, le=10.0)
    simulationEnabled: Optional[bool] = None
    maxRuntimeMinutes: Optional[int] = Field(default=None, ge=1, le=180)
    esp32DeviceId: Optional[str] = None


class SensorIngestPayload(BaseModel):
    farm_id: str = "farm-mandya-01"
    device_id: str = "esp32-gg-01"
    soil_moisture: float = Field(ge=0.0, le=100.0)
    temperature: float = Field(ge=-10.0, le=65.0)
    humidity: float = Field(ge=0.0, le=100.0)
    soil_ph: float = Field(ge=0.0, le=14.0)
    nitrogen: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    phosphorus: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    potassium: Optional[float] = Field(default=None, ge=0.0, le=350.0)
    rainfall: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    source: str = Field(default="esp32", pattern="^(esp32|simulation)$")

    @model_validator(mode="after")
    def reject_zero_disconnect(self):
        if (
            self.soil_moisture == 0.0
            and self.temperature == 0.0
            and self.humidity == 0.0
            and self.soil_ph == 0.0
        ):
            raise ValueError("Rejected sensor frame: all primary probes reported 0.0 (sensor disconnect).")
        return self


class SensorReadingOut(BaseModel):
    id: str
    farm_id: str
    device_id: str
    soil_moisture: float
    temperature: float
    humidity: float
    soil_ph: float
    nitrogen: Optional[float] = None
    phosphorus: Optional[float] = None
    potassium: Optional[float] = None
    rainfall: Optional[float] = None
    source: str
    data_type: str  # "measured" | "simulated"
    recorded_at: str


class PumpControlState(BaseModel):
    mode: str = "Auto"  # "Auto" | "Manual"
    pumpOn: bool = False
    emergencyStop: bool = False
    safetyAuthorized: bool = False
    maxRuntimeMinutes: int = 25
    isSimulated: bool = True
    hardwareConnected: bool = False
    activeRunId: Optional[str] = None
    startedAt: Optional[str] = None
    lastReason: str = "Initialized in safe Automatic OFF state."
    updatedAt: str = ""


class IrrigationModeRequest(BaseModel):
    mode: str = Field(pattern="^(Auto|Manual|auto|manual)$")


class IrrigationManualRequest(BaseModel):
    action: str = Field(pattern="^(on|off|emergency_stop|reset_emergency)$")
    user_authorized: bool = False
    safety_code: str = ""
    operator_email: str = "farmer@growguardian.io"
    notes: str = ""


class IrrigationHistoryRecord(BaseModel):
    id: str
    mode: str
    trigger_source: str
    action: str
    pump_type: str  # "simulated" | "hardware"
    safety_authorized: bool
    duration_minutes: float
    estimated_water_liters: float
    moisture_before: float
    moisture_after: Optional[float] = None
    status: str
    notes: str = ""
    started_at: str
    ended_at: Optional[str] = None


class CropRecommendRequest(BaseModel):
    farm_id: str = "farm-mandya-01"
    location: Optional[str] = None
    state: Optional[str] = None
    district: Optional[str] = None
    market: Optional[str] = None
    soil_moisture: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    soil_ph: Optional[float] = Field(default=None, ge=0.0, le=14.0)
    temperature: Optional[float] = Field(default=None, ge=-10.0, le=60.0)
    humidity: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    rainfall: Optional[float] = Field(default=None, ge=0.0, le=1000.0)
    nitrogen: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    phosphorus: Optional[float] = Field(default=None, ge=0.0, le=300.0)
    potassium: Optional[float] = Field(default=None, ge=0.0, le=350.0)
    water_availability: Optional[str] = Field(default=None, pattern="^(Low|Medium|High)$")
    area_hectares: Optional[float] = Field(default=None, gt=0.0, le=5000.0)


class VegetableAdviceItem(BaseModel):
    vegetable: str
    api_commodity_name: str
    soil_suitability: float
    current_modal_price_quintal: Optional[float] = None
    price_per_kg: Optional[float] = None
    market_name: str
    price_date: Optional[str] = None
    price_status: str  # "live_api" | "cached_fallback" | "unavailable"
    historical_price_trend: str
    trend_pct: Optional[float] = None
    estimated_cultivation_cost_inr: float
    expected_yield_quintals: float
    estimated_revenue_inr: Optional[float] = None
    estimated_profit_inr: Optional[float] = None
    water_requirement: str
    water_liters_per_cycle: float
    expected_harvesting_days: int
    combined_score: float
    explanation: str


class CropRecommendResponse(BaseModel):
    decision_id: str
    location: str
    state: str
    market_checked: str
    nutrient_data_note: str
    market_data_note: str
    best_recommendation: VegetableAdviceItem
    alternatives: List[VegetableAdviceItem]
    agent_analysis: str
    ollama_used: bool
    estimate_disclaimer: str
    created_at: str


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class AgentChatRequest(BaseModel):
    farm_id: str = "farm-mandya-01"
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatMessage] = Field(default_factory=list)


class AlertRecord(BaseModel):
    id: str
    alert_type: str
    severity: str
    title: str
    message: str
    metric_name: str
    metric_value: float
    threshold_value: float
    is_acknowledged: bool = False
    created_at: str
    acknowledged_at: Optional[str] = None
