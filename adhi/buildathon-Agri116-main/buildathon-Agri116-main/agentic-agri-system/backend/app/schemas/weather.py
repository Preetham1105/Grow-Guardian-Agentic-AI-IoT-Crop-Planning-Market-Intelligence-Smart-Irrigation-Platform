from datetime import datetime
from typing import List
from pydantic import BaseModel


class ForecastDay(BaseModel):
    date: str
    condition: str
    temp_min_c: float
    temp_max_c: float
    precipitation_mm: float
    precipitation_probability_pct: float
    humidity_pct: float
    wind_kmh: float


class WeatherResponse(BaseModel):
    provider: str
    fallback_mode: bool
    location_name: str
    latitude: float
    longitude: float
    temperature_c: float
    humidity_pct: float
    rainfall_mm: float
    wind_kmh: float
    condition: str
    irrigation_advisory: str
    forecast: List[ForecastDay]
    fetched_at: datetime
