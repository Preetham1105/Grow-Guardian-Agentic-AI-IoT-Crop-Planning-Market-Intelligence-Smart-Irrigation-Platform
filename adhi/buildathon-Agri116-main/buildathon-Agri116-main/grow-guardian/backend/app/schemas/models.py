from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, model_validator


# ── Users & Farms ────────────────────────────────────────────────────────────
class FarmProfile(BaseModel):
    farm_id: str = "farm-mandya-01"
    owner_uid: str = "demo-farmer-01"
    farm_name: str = "Grow Guardian Mandya Plot"
    location: str = "Mandya, Karnataka"
    preferred_market: str = "Mandya"
    state: str = "Karnataka"
    area_hectares: float = Field(default=2.0, gt=0.0, le=5000.0)
    soil_type: str = "Red Sandy Loam"
    current_crop: str = "Tomato"
    water_availability: str = Field(default="Medium", pattern="^(Low|Medium|High)$")
    water_tank_liters: float = Field(default=8500.0, ge=0.0)
    moisture_min_threshold: float = Field(default=38.0, ge=5.0, le=90.0)
    moisture_target: float = Field(default=62.0, ge=15.0, le=95.0)
    temp_max_threshold: float = Field(default=35.0, ge=10.0, le=55.0)
    ph_min_threshold: float = Field(default=5.8, ge=3.5, le=9.0)
    ph_max_threshold: float = Field(default=7.5, ge=4.0, le=10.0)
    simulation_enabled: bool = True
    esp32_device_id: str = "esp32-gg-01"


class FarmSettingsUpdate(BaseModel):
    farm_name: Optional[str] = None
    location: Optional[str] = None
    preferred_market: Optional[str] = None
    area_hectares: Optional[float] = Field(default=None, gt=0.0, le=5000.0)
    soil_type: Optional[str] = None
    current_crop: Optional[str] = None
    water_availability: Optional[str] = Field(default=None, pattern="^(Low|Medium|High)$")
    water_tank_liters: Optional[float] = Field(default=None, ge=0.0)
    moisture_min_threshold: Optional[float] = Field(default=None, ge=5.0, le=90.0)
    moisture_target: Optional[float] = Field(default=None, ge=15.0, le=95.0)
    temp_max_threshold: Optional[float] = Field(default=None, ge=10.0, le=55.0)
    ph_min_threshold: Optional[float] = Field(default=None, ge=3.5, le=9.0)
    ph_max_threshold: Optional[float] = Field(default=None, ge=4.0, le=10.0)
    simulation_enabled: Optional[bool] = None
    max_runtime_minutes: Optional[int] = Field(default=None, ge=1, le=180)
    esp32_device_id: Optional[str] = None


# ── IoT Sensor Readings ──────────────────────────────────────────────────────
class SensorIngestPayload(BaseModel):
    farm_id: str = "farm-mandya-01"
    device_id: str = "esp32-gg-01"
    soil_moisture: float = Field(ge=0.0, le=100.0)
    temperature: float = Field(ge=-10.0, le=65.0)
    humidity: float = Field(ge=0.0, le=100.0)
    soil_ph: float = Field(ge=0.0, le=14.0)
    light_intensity: Optional[float] = Field(default=None, ge=0.0, le=200000.0)
    nitrogen: float = Field(default=78.0, ge=0.0, le=300.0)
    phosphorus: float = Field(default=44.0, ge=0.0, le=300.0)
    potassium: float = Field(default=46.0, ge=0.0, le=350.0)
    rainfall_mm: float = Field(default=65.0, ge=0.0, le=1000.0)
    source: str = Field(default="esp32", pattern="^(esp32|simulation)$")

    @model_validator(mode="after")
    def reject_disconnected_zero_frame(self):
        if (
            self.soil_moisture == 0.0
            and self.temperature == 0.0
            and self.humidity == 0.0
            and self.soil_ph == 0.0
        ):
            raise ValueError("Invalid sensor frame: all primary sensor channels returned 0.0.")
        return self


class SensorReadingRecord(BaseModel):
    id: str
    farm_id: str
    device_id: str
    soil_moisture: float
    temperature: float
    humidity: float
    soil_ph: float
    light_intensity: Optional[float] = None
    nitrogen: float
    phosphorus: float
    potassium: float
    rainfall_mm: float
    source: str
    data_type: str  # "measured" | "simulated"
    recorded_at: str


# ── Pump Controls & Irrigation History ───────────────────────────────────────
class PumpControlState(BaseModel):
    farm_id: str
    mode: str = "auto"  # "auto" | "manual"
    pump_on: bool = False
    is_simulated: bool = True
    hardware_connected: bool = False
    safety_authorized: bool = False
    emergency_stop: bool = False
    max_runtime_minutes: int = 25
    active_run_id: Optional[str] = None
    pump_started_at: Optional[str] = None
    last_reason: str = "Initialized in safe OFF state."
    updated_at: str = ""


class PumpModeRequest(BaseModel):
    mode: str = Field(pattern="^(auto|manual)$")


class PumpCommandRequest(BaseModel):
    action: str = Field(pattern="^(on|off|emergency_stop|reset_emergency)$")
    user_authorized: bool = False
    safety_code: str = ""
    operator_email: str = "farmer@growguardian.io"
    notes: str = ""


class IrrigationEvent(BaseModel):
    id: str
    farm_id: str
    mode: str
    trigger_source: str
    action: str
    pump_mode: str  # "simulated" | "hardware"
    safety_authorized: bool
    duration_minutes: float
    estimated_water_liters: float
    moisture_before: float
    moisture_after: Optional[float] = None
    status: str  # "running" | "completed" | "emergency_stopped" | "blocked"
    notes: str = ""
    started_at: str
    ended_at: Optional[str] = None


# ── Market Intelligence & Price Prediction ───────────────────────────────────
class MarketPriceRecord(BaseModel):
    vegetable: str
    commodity_raw: str
    min_price_quintal: float
    max_price_quintal: float
    modal_price_quintal: float
    market_name: str
    district: str
    state: str
    arrival_date: str
    source: str
    is_live: bool


class PriceHorizonPrediction(BaseModel):
    horizon_days: int
    predicted_modal_price: float
    lower_bound_price: float
    upper_bound_price: float
    pct_change_from_latest: float


class PricePredictionResponse(BaseModel):
    vegetable: str
    market_name: str
    sufficient_history: bool
    history_points_used: int
    latest_modal_price: Optional[float] = None
    latest_date: Optional[str] = None
    trend_direction: str
    model_name: str
    confidence_r2: Optional[float] = None
    mae_rupees: Optional[float] = None
    horizons: List[PriceHorizonPrediction] = []
    disclaimer: str


# ── Agentic AI Crop Selection ────────────────────────────────────────────────
class CropSelectionRequest(BaseModel):
    farm_id: str = "farm-mandya-01"
    location: Optional[str] = None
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
    preferred_market: Optional[str] = None


class VegetableRecommendationDetail(BaseModel):
    vegetable: str
    agricultural_suitability_score: float
    current_modal_price_quintal: float
    price_source_is_live: bool
    price_last_updated: str
    historical_price_trend: str
    trend_pct_30d: float
    estimated_cultivation_cost_inr: float
    expected_yield_quintals: float
    estimated_revenue_inr: float
    estimated_profit_inr: float
    water_requirement_level: str
    water_requirement_liters_cycle: float
    estimated_harvest_days: int
    combined_score: float
    explanation: str


class CropSelectionResponse(BaseModel):
    decision_id: str
    farm_id: str
    location: str
    market_name: str
    best_vegetable: VegetableRecommendationDetail
    alternatives: List[VegetableRecommendationDetail]
    estimate_disclaimer: str
    created_at: str


# ── Assistant & Alerts ───────────────────────────────────────────────────────
class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class AssistantChatRequest(BaseModel):
    farm_id: str = "farm-mandya-01"
    message: str = Field(min_length=1, max_length=2000)
    history: List[ChatTurn] = Field(default_factory=list)


class AlertRecord(BaseModel):
    id: str
    farm_id: str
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
