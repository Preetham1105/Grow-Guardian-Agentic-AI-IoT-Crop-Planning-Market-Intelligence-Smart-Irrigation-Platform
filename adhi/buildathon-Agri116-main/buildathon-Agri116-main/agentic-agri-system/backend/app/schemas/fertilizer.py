from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel


class NutrientStatus(BaseModel):
    nutrient: str
    measured_or_input_mg_kg: float
    target_mg_kg: float
    deficit_mg_kg: float
    status: str  # deficient | optimal | excess
    data_source: str


class FertilizerActionItem(BaseModel):
    nutrient: str
    product_suggestion: str
    dosage_kg_per_hectare: float
    total_farm_kg: float
    organic_alternative: str
    application_timing: str
    data_type: str = "estimated"


class FertilizerAnalysisOut(BaseModel):
    id: Optional[int] = None
    farm_id: int
    crop_name: str
    area_hectares: float
    nutrient_statuses: List[NutrientStatus]
    deficient_nutrients: List[str]
    recommendations: List[FertilizerActionItem]
    wastage_reduction_tips: List[str]
    estimated_wastage_reduction_pct: float
    data_type_note: str = "NPK levels come from latest sensor/soil frame; fertilizer dosages & savings are estimated."
    created_at: Optional[datetime] = None


class ResourceReportOut(BaseModel):
    farm_id: int
    total_irrigation_events: int
    total_estimated_water_liters: float
    water_available_liters: float
    water_tank_capacity_liters: float
    baseline_flood_irrigation_liters: float
    estimated_water_saved_liters: float
    water_efficiency_pct: float
    fertilizer_analyses_count: int
    avg_wastage_reduction_pct: float
    sensor_readings_count: int
    active_alerts_count: int
    recommendations_summary: List[str]
