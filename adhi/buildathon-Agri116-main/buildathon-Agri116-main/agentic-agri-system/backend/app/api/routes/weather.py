from fastapi import APIRouter, Depends

from app.api.deps import get_owned_farm
from app.models.entities import Farm
from app.schemas.weather import WeatherResponse
from app.services.weather_service import get_weather_for_location


router = APIRouter(prefix="/api/weather", tags=["Weather Integration"])


@router.get("/{farm_id}", response_model=WeatherResponse)
async def get_farm_weather(farm: Farm = Depends(get_owned_farm)):
    return await get_weather_for_location(farm.location_name, farm.latitude, farm.longitude)
