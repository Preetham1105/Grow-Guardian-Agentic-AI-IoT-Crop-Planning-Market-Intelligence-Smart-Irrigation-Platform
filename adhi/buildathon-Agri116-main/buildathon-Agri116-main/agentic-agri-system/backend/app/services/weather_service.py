from datetime import datetime, timedelta, timezone
from typing import Dict, Tuple

import httpx

from app.core.config import settings
from app.schemas.weather import ForecastDay, WeatherResponse


_WEATHER_CACHE: Dict[str, Tuple[datetime, WeatherResponse]] = {}

_WMO_CODES = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Depositing Rime Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    61: "Light Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    80: "Rain Showers",
    81: "Moderate Showers",
    82: "Heavy Showers",
    95: "Thunderstorm",
}


def _build_irrigation_advisory(temp_c: float, rain_mm: float, forecast: list[ForecastDay]) -> str:
    upcoming_rain = sum(day.precipitation_mm for day in forecast[:2])
    max_prob = max((day.precipitation_probability_pct for day in forecast[:2]), default=0.0)
    if rain_mm >= 5.0 or upcoming_rain >= 12.0 or max_prob >= 70.0:
        return (
            f"Rain expected ({upcoming_rain:.1f} mm over next 48h, max prob {max_prob:.0f}%). "
            "Hold non-critical irrigation to save water and prevent root waterlogging."
        )
    if temp_c >= 33.0:
        return (
            f"High heat ({temp_c:.1f}°C) increases evapotranspiration. Prefer early-morning or dusk irrigation."
        )
    return "Weather conditions are favorable for normal precision irrigation scheduling."


def _fallback_weather(location_name: str, latitude: float, longitude: float, reason: str) -> WeatherResponse:
    now = datetime.now(timezone.utc)
    days = []
    sample_patterns = [
        ("Partly Cloudy", 20.0, 29.0, 1.2, 20.0, 62.0, 9.5),
        ("Light Rain", 19.5, 26.0, 8.5, 65.0, 74.0, 12.0),
        ("Mainly Clear", 20.5, 30.0, 0.0, 10.0, 56.0, 8.0),
        ("Clear Sky", 21.0, 31.5, 0.0, 5.0, 52.0, 7.5),
        ("Partly Cloudy", 20.0, 28.5, 2.0, 30.0, 64.0, 10.0),
    ]
    for idx, pat in enumerate(sample_patterns):
        d = (now + timedelta(days=idx)).strftime("%Y-%m-%d")
        days.append(
            ForecastDay(
                date=d,
                condition=pat[0],
                temp_min_c=pat[1],
                temp_max_c=pat[2],
                precipitation_mm=pat[3],
                precipitation_probability_pct=pat[4],
                humidity_pct=pat[5],
                wind_kmh=pat[6],
            )
        )
    return WeatherResponse(
        provider=f"{settings.WEATHER_PROVIDER} (offline-fallback: {reason})",
        fallback_mode=True,
        location_name=location_name,
        latitude=latitude,
        longitude=longitude,
        temperature_c=27.4,
        humidity_pct=62.0,
        rainfall_mm=1.2,
        wind_kmh=9.5,
        condition="Partly Cloudy",
        irrigation_advisory=_build_irrigation_advisory(27.4, 1.2, days),
        forecast=days,
        fetched_at=now,
    )


async def _fetch_open_meteo(location_name: str, latitude: float, longitude: float) -> WeatherResponse:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": latitude,
        "longitude": longitude,
        "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,wind_speed_10m_max",
        "timezone": "auto",
        "forecast_days": 5,
    }
    async with httpx.AsyncClient(timeout=8.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        data = resp.json()

    curr = data.get("current", {})
    daily = data.get("daily", {})
    dates = daily.get("time", [])
    codes = daily.get("weather_code", [])
    t_maxs = daily.get("temperature_2m_max", [])
    t_mins = daily.get("temperature_2m_min", [])
    precip_sums = daily.get("precipitation_sum", [])
    precip_probs = daily.get("precipitation_probability_max", [])
    winds = daily.get("wind_speed_10m_max", [])

    curr_hum = float(curr.get("relative_humidity_2m", 60.0))
    forecast: list[ForecastDay] = []
    for i, d in enumerate(dates[:5]):
        code = int(codes[i]) if i < len(codes) and codes[i] is not None else 1
        forecast.append(
            ForecastDay(
                date=str(d),
                condition=_WMO_CODES.get(code, "Partly Cloudy"),
                temp_min_c=float(t_mins[i]) if i < len(t_mins) and t_mins[i] is not None else 20.0,
                temp_max_c=float(t_maxs[i]) if i < len(t_maxs) and t_maxs[i] is not None else 30.0,
                precipitation_mm=float(precip_sums[i]) if i < len(precip_sums) and precip_sums[i] is not None else 0.0,
                precipitation_probability_pct=float(precip_probs[i]) if i < len(precip_probs) and precip_probs[i] is not None else 15.0,
                humidity_pct=curr_hum,
                wind_kmh=float(winds[i]) if i < len(winds) and winds[i] is not None else 8.0,
            )
        )

    temp_c = float(curr.get("temperature_2m", 26.5))
    rain_mm = float(curr.get("precipitation", 0.0))
    wind_kmh = float(curr.get("wind_speed_10m", 8.0))
    curr_code = int(curr.get("weather_code", 1))

    return WeatherResponse(
        provider="open-meteo",
        fallback_mode=False,
        location_name=location_name,
        latitude=latitude,
        longitude=longitude,
        temperature_c=temp_c,
        humidity_pct=curr_hum,
        rainfall_mm=rain_mm,
        wind_kmh=wind_kmh,
        condition=_WMO_CODES.get(curr_code, "Partly Cloudy"),
        irrigation_advisory=_build_irrigation_advisory(temp_c, rain_mm, forecast),
        forecast=forecast,
        fetched_at=datetime.now(timezone.utc),
    )


async def _fetch_openweathermap(location_name: str, latitude: float, longitude: float) -> WeatherResponse:
    api_key = settings.OPENWEATHERMAP_API_KEY.strip()
    if not api_key:
        raise RuntimeError("OPENWEATHERMAP_API_KEY is not configured")

    async with httpx.AsyncClient(timeout=8.0) as client:
        curr_resp = await client.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={"lat": latitude, "lon": longitude, "appid": api_key, "units": "metric"},
        )
        curr_resp.raise_for_status()
        curr = curr_resp.json()

        fc_resp = await client.get(
            "https://api.openweathermap.org/data/2.5/forecast",
            params={"lat": latitude, "lon": longitude, "appid": api_key, "units": "metric"},
        )
        fc_resp.raise_for_status()
        fc = fc_resp.json()

    by_day: Dict[str, list[dict]] = {}
    for entry in fc.get("list", []):
        dt_txt = str(entry.get("dt_txt", ""))[:10]
        if dt_txt:
            by_day.setdefault(dt_txt, []).append(entry)

    forecast: list[ForecastDay] = []
    for day_str, entries in list(by_day.items())[:5]:
        t_mins = [float(e["main"]["temp_min"]) for e in entries]
        t_maxs = [float(e["main"]["temp_max"]) for e in entries]
        hums = [float(e["main"]["humidity"]) for e in entries]
        rains = [float(e.get("rain", {}).get("3h", 0.0)) for e in entries]
        pops = [float(e.get("pop", 0.0)) * 100.0 for e in entries]
        winds = [float(e.get("wind", {}).get("speed", 2.0)) * 3.6 for e in entries]
        cond = entries[0]["weather"][0]["description"].title() if entries[0].get("weather") else "Clear"
        forecast.append(
            ForecastDay(
                date=day_str,
                condition=cond,
                temp_min_c=round(min(t_mins), 1),
                temp_max_c=round(max(t_maxs), 1),
                precipitation_mm=round(sum(rains), 1),
                precipitation_probability_pct=round(max(pops), 0),
                humidity_pct=round(sum(hums) / len(hums), 1),
                wind_kmh=round(sum(winds) / len(winds), 1),
            )
        )

    temp_c = float(curr["main"]["temp"])
    hum = float(curr["main"]["humidity"])
    rain_mm = float(curr.get("rain", {}).get("1h", 0.0))
    wind_kmh = round(float(curr.get("wind", {}).get("speed", 2.0)) * 3.6, 1)
    cond = curr["weather"][0]["description"].title() if curr.get("weather") else "Clear"

    return WeatherResponse(
        provider="openweathermap",
        fallback_mode=False,
        location_name=location_name,
        latitude=latitude,
        longitude=longitude,
        temperature_c=temp_c,
        humidity_pct=hum,
        rainfall_mm=rain_mm,
        wind_kmh=wind_kmh,
        condition=cond,
        irrigation_advisory=_build_irrigation_advisory(temp_c, rain_mm, forecast),
        forecast=forecast,
        fetched_at=datetime.now(timezone.utc),
    )


async def get_weather_for_location(
    location_name: str,
    latitude: float,
    longitude: float,
) -> WeatherResponse:
    cache_key = f"{settings.WEATHER_PROVIDER}:{latitude:.3f}:{longitude:.3f}"
    cached = _WEATHER_CACHE.get(cache_key)
    if cached and (datetime.now(timezone.utc) - cached[0]) < timedelta(minutes=10):
        return cached[1]

    try:
        if settings.WEATHER_PROVIDER.lower() == "openweathermap":
            result = await _fetch_openweathermap(location_name, latitude, longitude)
        else:
            result = await _fetch_open_meteo(location_name, latitude, longitude)
        _WEATHER_CACHE[cache_key] = (datetime.now(timezone.utc), result)
        return result
    except Exception as exc:
        if cached:
            # Return stale cache marked as fallback rather than breaking UI
            stale = cached[1].model_copy(
                update={
                    "fallback_mode": True,
                    "provider": f"{cached[1].provider} (cached-fallback: {exc.__class__.__name__})",
                }
            )
            return stale
        return _fallback_weather(location_name, latitude, longitude, exc.__class__.__name__)
