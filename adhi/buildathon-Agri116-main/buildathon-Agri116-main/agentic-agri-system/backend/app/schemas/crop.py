from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field


class CropRecommendRequest(BaseModel):
    farm_id: Optional[int] = None
    nitrogen: float = Field(ge=0.0, le=300.0)
    phosphorus: float = Field(ge=0.0, le=300.0)
    potassium: float = Field(ge=0.0, le=350.0)
    temperature: float = Field(ge=-10.0, le=60.0)
    humidity: float = Field(ge=0.0, le=100.0)
    soil_ph: float = Field(ge=0.0, le=14.0)
    rainfall: float = Field(ge=0.0, le=1000.0)


class CropAlternative(BaseModel):
    crop: str
    confidence: float


class CropRecommendResponse(BaseModel):
    id: Optional[int] = None
    recommended_crop: str
    confidence_score: float
    alternatives: List[CropAlternative]
    explanation: str
    model_version: str
    data_type: str = "estimated"
    created_at: Optional[datetime] = None


class CropModelInfo(BaseModel):
    model_name: str
    model_version: str
    accuracy: float
    f1_macro: float
    dataset_samples: int
    supported_crops: List[str]
    features: List[str]
