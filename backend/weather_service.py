"""Free keyless Open-Meteo weather forecasting, geocoding, and agronomic alert service.

API: https://api.open-meteo.com/v1/forecast
Geocoding: https://geocoding-api.open-meteo.com/v1/search
Attribution: Weather data by Open-Meteo.com (CC BY 4.0) — Zero API key required.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Literal

try:
    import httpx
except ImportError:  # Fallback to standard-library urllib if run outside .venv
    httpx = None  # type: ignore[assignment]

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(dotenv_path: os.PathLike[str] | str | None = None, **_kwargs: Any) -> bool:
        return False

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

DEFAULT_LOCATION_NAME = "Mandya, Karnataka, India"
DEFAULT_LAT = 12.52
DEFAULT_LON = 76.90
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
OPEN_METEO_ATTRIBUTION = "Weather data by Open-Meteo.com (CC BY 4.0)"

ScenarioType = Literal[
    "normal_mandya",
    "rain_expected",
    "dry_heatwave",
    "normal_optimal",
    "dry_drought",
    "rain_incoming",
    "heatwave_stress",
]

_CACHE_TTL_SEC = 600.0
_GEO_CACHE_TTL_SEC = 3600.0
_lock = threading.Lock()
_weather_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_geocode_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
# Only set when explicit simulator / test override is invoked
_active_test_scenario: ScenarioType | None = None


def get_mock_scenario() -> ScenarioType:
    """Return active explicit simulator scenario (or 'normal_mandya' when unoverridden)."""
    with _lock:
        return _active_test_scenario or "normal_mandya"


def set_mock_scenario(scenario: ScenarioType | None) -> ScenarioType:
    """Activate or clear an explicit simulator/test weather scenario override."""
    global _active_test_scenario
    valid: tuple[ScenarioType, ...] = (
        "normal_mandya",
        "rain_expected",
        "dry_heatwave",
        "normal_optimal",
        "dry_drought",
        "rain_incoming",
        "heatwave_stress",
    )
    if scenario is not None and scenario not in valid:
        raise ValueError(f"Unsupported weather scenario: {scenario}")
    with _lock:
        _active_test_scenario = scenario
        _weather_cache.clear()
    return scenario or "normal_mandya"


def clear_weather_cache() -> None:
    """Invalidate cached weather responses."""
    with _lock:
        _weather_cache.clear()


def _http_get_json(url: str, params: dict[str, Any], timeout_sec: float = 8.0) -> dict[str, Any]:
    """Fetch JSON cleanly with strict timeout."""
    if httpx is not None:
        with httpx.Client(timeout=timeout_sec) as client:
            resp = client.get(url, params=params)
            resp.raise_for_status()
            return dict(resp.json())

    query = urllib.parse.urlencode(params)
    req = urllib.request.Request(f"{url}?{query}", method="GET")
    with urllib.request.urlopen(req, timeout=timeout_sec) as resp:  # noqa: S310
        return dict(json.loads(resp.read().decode("utf-8")))


def decode_weather_code(code: int | None, wind_speed_kmh: float | None = None) -> tuple[str, str]:
    """Translate Open-Meteo WMO weather code into readable label + Lucide icon key."""
    wmo = int(code) if code is not None else 0
    wind = float(wind_speed_kmh or 0.0)

    if wmo in (95, 96, 99):
        return "Thunderstorm", "thunderstorm"
    if wmo in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        if wmo in (65, 82):
            return "Heavy Rain", "rainy"
        if wmo in (61, 80, 51, 53):
            return "Light Rain / Showers", "rainy"
        return "Rainy", "rainy"
    if wind >= 28.0:
        return "Windy", "windy"
    if wmo == 0:
        return "Sunny / Clear Sky", "sunny"
    if wmo in (1, 2):
        return "Partly Cloudy", "partly_cloudy"
    if wmo in (3, 45, 48):
        return "Cloudy / Overcast" if wmo == 3 else "Fog / Mist", "cloudy"
    return "Clear", "sunny"


def _uv_label(uv: float) -> str:
    if uv >= 11:
        return "Extreme"
    if uv >= 8:
        return "Very High"
    if uv >= 6:
        return "High"
    if uv >= 3:
        return "Moderate"
    return "Low"


def search_locations(query: str, count: int = 8) -> dict[str, Any]:
    """Geocode free-text location names dynamically via Open-Meteo Geocoding API (no key)."""
    q = (query or "").strip()
    if len(q) < 2:
        raise ValueError("Location query must be at least 2 characters.")

    cache_key = q.lower()
    now_ts = time.monotonic()
    with _lock:
        cached = _geocode_cache.get(cache_key)
        if cached and (now_ts - cached[0]) < _GEO_CACHE_TTL_SEC:
            return {"status": "ok", "query": q, "count": len(cached[1]), "results": cached[1], "source": "open_meteo_geocoding"}

    raw = _http_get_json(
        OPEN_METEO_GEOCODE_URL,
        {"name": q, "count": max(1, min(15, count * 2)), "language": "en", "format": "json"},
        timeout_sec=7.0,
    )
    items = raw.get("results") or []
    items.sort(key=lambda it: (0 if str(it.get("country_code", "")).upper() == "IN" else 1, -(it.get("population") or 0)))

    normalized: list[dict[str, Any]] = []
    for it in items[:count]:
        name = str(it.get("name") or "")
        admin1 = str(it.get("admin1") or "")
        country = str(it.get("country") or "")
        parts = [p for p in (name, admin1, country) if p]
        normalized.append(
            {
                "id": it.get("id"),
                "name": name,
                "admin1": admin1,
                "country": country,
                "country_code": str(it.get("country_code") or ""),
                "latitude": round(float(it["latitude"]), 4),
                "longitude": round(float(it["longitude"]), 4),
                "timezone": str(it.get("timezone") or "Asia/Kolkata"),
                "display_name": ", ".join(parts),
            }
        )

    with _lock:
        _geocode_cache[cache_key] = (now_ts, normalized)

    return {
        "status": "ok" if normalized else "empty",
        "query": q,
        "count": len(normalized),
        "results": normalized,
        "source": "open_meteo_geocoding",
        "attribution": OPEN_METEO_ATTRIBUTION,
    }


def _fetch_open_meteo_by_coords(
    *,
    latitude: float,
    longitude: float,
    location_label: str,
) -> dict[str, Any]:
    """Fetch live Open-Meteo current + 24h hourly + 7-day daily forecast."""
    om_json = _http_get_json(
        OPEN_METEO_FORECAST_URL,
        {
            "latitude": round(float(latitude), 4),
            "longitude": round(float(longitude), 4),
            "current": (
                "temperature_2m,relative_humidity_2m,rain,precipitation,"
                "weather_code,wind_speed_10m,uv_index,cloud_cover"
            ),
            "hourly": (
                "temperature_2m,relative_humidity_2m,precipitation_probability,"
                "rain,precipitation,wind_speed_10m,uv_index,weather_code"
            ),
            "daily": (
                "weather_code,temperature_2m_max,temperature_2m_min,"
                "precipitation_sum,precipitation_probability_max,wind_speed_10m_max,uv_index_max"
            ),
            "forecast_days": 7,
            "timezone": "Asia/Kolkata",
        },
        timeout_sec=8.0,
    )

    cur = om_json.get("current") or {}
    hourly = om_json.get("hourly") or {}
    daily = om_json.get("daily") or {}

    h_times = hourly.get("time") or []
    h_temps = hourly.get("temperature_2m") or []
    h_hums = hourly.get("relative_humidity_2m") or []
    h_pops = hourly.get("precipitation_probability") or []
    h_rains = hourly.get("rain") or hourly.get("precipitation") or []
    h_winds = hourly.get("wind_speed_10m") or []
    h_uvs = hourly.get("uv_index") or []
    h_codes = hourly.get("weather_code") or []

    cur_time_str = str(cur.get("time") or "")
    start_idx = 0
    if cur_time_str and h_times:
        cur_hour_prefix = cur_time_str[:13]
        for i, ht in enumerate(h_times):
            if str(ht).startswith(cur_hour_prefix):
                start_idx = i
                break

    hourly_points: list[dict[str, Any]] = []
    for i in range(start_idx, min(len(h_times), start_idx + 24)):
        t_val = float(h_temps[i] if i < len(h_temps) and h_temps[i] is not None else cur.get("temperature_2m", 0.0))
        hum_val = int(round(float(h_hums[i] if i < len(h_hums) and h_hums[i] is not None else cur.get("relative_humidity_2m", 60))))
        pop_val = float(h_pops[i] if i < len(h_pops) and h_pops[i] is not None else 0.0)
        rain_val = float(h_rains[i] if i < len(h_rains) and h_rains[i] is not None else 0.0)
        wind_val = float(h_winds[i] if i < len(h_winds) and h_winds[i] is not None else cur.get("wind_speed_10m", 0.0))
        uv_val = float(h_uvs[i] if i < len(h_uvs) and h_uvs[i] is not None else cur.get("uv_index", 0.0))
        code_val = int(h_codes[i] if i < len(h_codes) and h_codes[i] is not None else cur.get("weather_code", 0))
        cond_label, icon_key = decode_weather_code(code_val, wind_val)
        ts_str = str(h_times[i])
        hourly_points.append(
            {
                "time": ts_str[-5:],
                "iso_time": ts_str,
                "hours_ahead": i - start_idx,
                "temp_c": round(t_val, 1),
                "humidity": hum_val,
                "rain_prob": round(pop_val, 1),
                "rain_mm": round(rain_val, 2),
                "wind_kmh": round(wind_val, 1),
                "uv_index": round(uv_val, 1),
                "weather_code": code_val,
                "condition": cond_label,
                "icon": icon_key,
                "is_forecast": i > start_idx,
            }
        )

    if not hourly_points:
        raise RuntimeError("Open-Meteo returned empty hourly forecast")

    slots = [
        {
            "time_label": p["time"],
            "hours_ahead": p["hours_ahead"],
            "temp_c": p["temp_c"],
            "rain_probability_percent": p["rain_prob"],
            "rain_mm": p["rain_mm"],
            "condition": p["condition"],
        }
        for idx, p in enumerate(hourly_points)
        if idx % 3 == 0
    ] or [
        {
            "time_label": p["time"],
            "hours_ahead": p["hours_ahead"],
            "temp_c": p["temp_c"],
            "rain_probability_percent": p["rain_prob"],
            "rain_mm": p["rain_mm"],
            "condition": p["condition"],
        }
        for p in hourly_points[:8]
    ]

    d_dates = daily.get("time") or []
    d_codes = daily.get("weather_code") or []
    d_tmax = daily.get("temperature_2m_max") or []
    d_tmin = daily.get("temperature_2m_min") or []
    d_rain = daily.get("precipitation_sum") or []
    d_pop = daily.get("precipitation_probability_max") or []
    d_wind = daily.get("wind_speed_10m_max") or []
    d_uv = daily.get("uv_index_max") or []

    daily_forecast: list[dict[str, Any]] = []
    for i, d_str in enumerate(d_dates[:7]):
        try:
            day_name = datetime.strptime(str(d_str)[:10], "%Y-%m-%d").strftime("%a")
        except ValueError:
            day_name = str(d_str)
        tmax_v = round(float(d_tmax[i] if i < len(d_tmax) and d_tmax[i] is not None else 30.0), 1)
        tmin_v = round(float(d_tmin[i] if i < len(d_tmin) and d_tmin[i] is not None else 20.0), 1)
        rain_s = round(float(d_rain[i] if i < len(d_rain) and d_rain[i] is not None else 0.0), 2)
        pop_m = round(float(d_pop[i] if i < len(d_pop) and d_pop[i] is not None else 0.0), 1)
        wind_m = round(float(d_wind[i] if i < len(d_wind) and d_wind[i] is not None else 10.0), 1)
        uv_m = round(float(d_uv[i] if i < len(d_uv) and d_uv[i] is not None else 5.0), 1)
        d_code = int(d_codes[i] if i < len(d_codes) and d_codes[i] is not None else 0)
        cond_d, icon_d = decode_weather_code(d_code, wind_m)
        daily_forecast.append(
            {
                "date": str(d_str),
                "day_name": "Today" if i == 0 else day_name,
                "temp_max_c": tmax_v,
                "temp_min_c": tmin_v,
                "precipitation_mm": rain_s,
                "rain_probability_max_pct": pop_m,
                "wind_speed_max_kmh": wind_m,
                "uv_index_max": uv_m,
                "weather_code": d_code,
                "condition": cond_d,
                "icon": icon_d,
                "is_forecast": True,
            }
        )

    cur_temp = round(float(cur.get("temperature_2m", hourly_points[0]["temp_c"])), 1)
    cur_hum = int(round(float(cur.get("relative_humidity_2m", hourly_points[0]["humidity"]))))
    cur_wind = round(float(cur.get("wind_speed_10m", hourly_points[0]["wind_kmh"])), 1)
    cur_rain = round(float(cur.get("rain", cur.get("precipitation", 0.0)) or 0.0), 2)
    cur_uv = round(float(cur.get("uv_index", hourly_points[0]["uv_index"]) or 0.0), 1)
    cur_cloud = int(round(float(cur.get("cloud_cover", 0) or 0)))
    cur_code = int(cur.get("weather_code", hourly_points[0]["weather_code"]) or 0)
    cur_cond, cur_icon = decode_weather_code(cur_code, cur_wind)

    today_max = daily_forecast[0]["temp_max_c"] if daily_forecast else max(p["temp_c"] for p in hourly_points)
    today_min = daily_forecast[0]["temp_min_c"] if daily_forecast else min(p["temp_c"] for p in hourly_points)
    max_pop_24h = max(p["rain_prob"] for p in hourly_points)
    avg_pop_24h = round(sum(p["rain_prob"] for p in hourly_points) / len(hourly_points), 1)
    total_rain_24h = round(sum(p["rain_mm"] for p in hourly_points), 2)
    max_wind_24h = max(p["wind_kmh"] for p in hourly_points)

    return {
        "status": "ok",
        "available": True,
        "error": None,
        "location": location_label,
        "latitude": round(float(latitude), 4),
        "longitude": round(float(longitude), 4),
        "source": "open_meteo",
        "provider": "Open-Meteo Free Weather API",
        "attribution": OPEN_METEO_ATTRIBUTION,
        "attribution_url": "https://open-meteo.com/",
        "is_simulated_scenario": False,
        "scenario": "live",
        "fallback_reason": None,
        "measurement_note": (
            "Current conditions reflect live Open-Meteo readings for the selected coordinates; "
            "24h hourly and 7-day charts represent forecast projections."
        ),
        "current": {
            "temp_c": cur_temp,
            "feels_like_c": cur_temp,
            "humidity_percent": cur_hum,
            "rainfall_mm": cur_rain,
            "rain_mm_now": cur_rain,
            "rain_probability_percent": hourly_points[0]["rain_prob"],
            "wind_speed_kmh": cur_wind,
            "max_temp_c": today_max,
            "min_temp_c": today_min,
            "uv_index": cur_uv,
            "uv_category": _uv_label(cur_uv),
            "cloud_cover_percent": cur_cloud,
            "weather_code": cur_code,
            "condition": cur_cond,
            "icon": cur_icon,
            "description": f"{cur_cond} across {location_label}",
            "is_forecast": False,
        },
        "forecast_24h": {
            "rain_probability_percent": round(max_pop_24h, 1),
            "avg_rain_probability_percent": avg_pop_24h,
            "expected_rain_mm": total_rain_24h,
            "max_temp_c": today_max,
            "min_temp_c": today_min,
            "max_wind_kmh": round(max_wind_24h, 1),
            "summary": (
                f"Live Open-Meteo 24h forecast for {location_label}: {cur_cond}, {cur_temp}°C "
                f"(High {today_max}°C / Low {today_min}°C), wind {cur_wind} km/h, UV {cur_uv}. "
                f"Peak rain probability {max_pop_24h:.0f}% (~{total_rain_24h:.1f} mm expected)."
            ),
            "hourly": hourly_points,
            "slots": slots,
            "is_forecast": True,
        },
        "hourly": hourly_points,
        "daily": daily_forecast,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def _build_simulator_scenario_weather(scenario: ScenarioType) -> dict[str, Any]:
    """Deterministic weather profile used ONLY when an explicit test or field simulator preset is triggered."""
    now_ist = datetime.now(timezone(timedelta(hours=5, minutes=30)))

    if scenario in ("rain_expected", "rain_incoming"):
        temp_now, hum, wind, rain_now, max_pop, rain_24h, tmax, tmin, uv, code = (
            25.2, 85, 18.5, 2.4, 84.0, 22.5, 27.5, 21.8, 3.0, 63
        )
    elif scenario in ("dry_heatwave", "heatwave_stress"):
        temp_now = 41.0 if scenario == "heatwave_stress" else 36.2
        hum, wind, rain_now, max_pop, rain_24h, tmax, tmin, uv, code = (
            28, 16.0, 0.0, 8.0, 0.0, temp_now + 1.0, 25.0, 9.5, 0
        )
    elif scenario == "dry_drought":
        temp_now, hum, wind, rain_now, max_pop, rain_24h, tmax, tmin, uv, code = (
            35.0, 40, 14.0, 0.0, 10.0, 0.0, 36.5, 23.0, 8.5, 1
        )
    else:
        temp_now, hum, wind, rain_now, max_pop, rain_24h, tmax, tmin, uv, code = (
            28.8, 62, 11.2, 0.0, 20.0, 0.2, 31.2, 20.4, 6.2, 2
        )

    cond_label, icon_key = decode_weather_code(code, wind)
    hourly_points: list[dict[str, Any]] = []
    for h in range(24):
        dt_slot = now_ist + timedelta(hours=h)
        hourly_points.append(
            {
                "time": dt_slot.strftime("%H:%M"),
                "iso_time": dt_slot.isoformat(),
                "hours_ahead": h,
                "temp_c": round(temp_now - (2.0 if 0 <= dt_slot.hour <= 6 else 0.0), 1),
                "humidity": hum,
                "rain_prob": round(max_pop if h < 12 else max_pop * 0.6, 1),
                "rain_mm": round(rain_24h / 12.0 if h < 12 else 0.0, 2),
                "wind_kmh": wind,
                "uv_index": uv if 9 <= dt_slot.hour <= 16 else 0.5,
                "weather_code": code,
                "condition": cond_label,
                "icon": icon_key,
                "is_forecast": h > 0,
            }
        )

    slots = [
        {
            "time_label": p["time"],
            "hours_ahead": p["hours_ahead"],
            "temp_c": p["temp_c"],
            "rain_probability_percent": p["rain_prob"],
            "rain_mm": p["rain_mm"],
            "condition": p["condition"],
        }
        for i, p in enumerate(hourly_points)
        if i % 3 == 0
    ]

    daily_forecast: list[dict[str, Any]] = []
    for d in range(7):
        day_dt = now_ist + timedelta(days=d)
        daily_forecast.append(
            {
                "date": day_dt.strftime("%Y-%m-%d"),
                "day_name": "Today" if d == 0 else day_dt.strftime("%a"),
                "temp_max_c": tmax,
                "temp_min_c": tmin,
                "precipitation_mm": rain_24h if d == 0 else round(rain_24h * 0.35, 1),
                "rain_probability_max_pct": max_pop,
                "wind_speed_max_kmh": wind,
                "uv_index_max": uv,
                "weather_code": code,
                "condition": cond_label,
                "icon": icon_key,
                "is_forecast": True,
            }
        )

    return {
        "status": "ok",
        "available": True,
        "error": None,
        "location": DEFAULT_LOCATION_NAME,
        "latitude": DEFAULT_LAT,
        "longitude": DEFAULT_LON,
        "source": "simulator_override",
        "provider": "Grow Guardian Field Scenario Override",
        "attribution": OPEN_METEO_ATTRIBUTION,
        "attribution_url": "https://open-meteo.com/",
        "is_simulated_scenario": True,
        "scenario": scenario,
        "fallback_reason": f"Explicit simulator scenario active: {scenario}",
        "measurement_note": "Simulated weather test scenario explicitly triggered via simulator/test controls.",
        "current": {
            "temp_c": temp_now,
            "feels_like_c": temp_now,
            "humidity_percent": hum,
            "rainfall_mm": rain_now,
            "rain_mm_now": rain_now,
            "rain_probability_percent": hourly_points[0]["rain_prob"],
            "wind_speed_kmh": wind,
            "max_temp_c": tmax,
            "min_temp_c": tmin,
            "uv_index": uv,
            "uv_category": _uv_label(uv),
            "cloud_cover_percent": 75 if "rain" in scenario else 25,
            "weather_code": code,
            "condition": cond_label,
            "icon": icon_key,
            "description": f"Simulated scenario ({scenario}): {cond_label}",
            "is_forecast": False,
        },
        "forecast_24h": {
            "rain_probability_percent": max_pop,
            "avg_rain_probability_percent": round(max_pop * 0.8, 1),
            "expected_rain_mm": rain_24h,
            "max_temp_c": tmax,
            "min_temp_c": tmin,
            "max_wind_kmh": wind,
            "summary": (
                f"Scenario [{scenario}] for Mandya: {cond_label}, {temp_now}°C, "
                f"{max_pop:.0f}% 24h rain probability (~{rain_24h:.1f} mm)."
            ),
            "hourly": hourly_points,
            "slots": slots,
            "is_forecast": True,
        },
        "hourly": hourly_points,
        "daily": daily_forecast,
        "fetched_at": datetime.now(timezone.utc).isoformat(),
    }


def _resolve_active_farm_coords() -> tuple[float, float, str]:
    try:
        from backend.storage import get_farm_settings

        farm = get_farm_settings()
        lat = float(farm.get("latitude", DEFAULT_LAT))
        lon = float(farm.get("longitude", DEFAULT_LON))
        loc = str(farm.get("location") or DEFAULT_LOCATION_NAME)
        return lat, lon, loc
    except Exception:
        return DEFAULT_LAT, DEFAULT_LON, DEFAULT_LOCATION_NAME


def get_weather_forecast(
    force_refresh: bool = False,
    *,
    location: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    prefer_live: bool = False,
) -> dict[str, Any]:
    """Return live weather data from Open-Meteo (or explicit simulator override / graceful error)."""
    with _lock:
        active_override = _active_test_scenario

    # Only use simulator weather when explicitly requested via test/scenario endpoint (no fake fallback!)
    if active_override is not None and not prefer_live and not location and latitude is None and longitude is None:
        return _build_simulator_scenario_weather(active_override)

    if latitude is not None and longitude is not None:
        lat, lon = float(latitude), float(longitude)
        loc_label = (location or f"{lat:.2f}°N, {lon:.2f}°E").strip()
    elif location and location.strip():
        loc_label = location.strip()
        try:
            geo = search_locations(loc_label, count=1)
            if geo.get("results"):
                first = geo["results"][0]
                lat, lon = float(first["latitude"]), float(first["longitude"])
                loc_label = first["display_name"]
            else:
                return {
                    "status": "error",
                    "available": False,
                    "error": f"Location '{loc_label}' could not be found by Open-Meteo Geocoding.",
                    "location": loc_label,
                    "latitude": None,
                    "longitude": None,
                    "source": "open_meteo_invalid_location",
                    "provider": "Open-Meteo Free Weather API",
                    "attribution": OPEN_METEO_ATTRIBUTION,
                    "attribution_url": "https://open-meteo.com/",
                    "current": None,
                    "forecast_24h": None,
                    "hourly": [],
                    "daily": [],
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                }
        except Exception as exc:
            return {
                "status": "error",
                "available": False,
                "error": f"Location geocoding failed: {exc}",
                "location": loc_label,
                "latitude": None,
                "longitude": None,
                "source": "open_meteo_unavailable",
                "provider": "Open-Meteo Free Weather API",
                "attribution": OPEN_METEO_ATTRIBUTION,
                "attribution_url": "https://open-meteo.com/",
                "current": None,
                "forecast_24h": None,
                "hourly": [],
                "daily": [],
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
    else:
        lat, lon, loc_label = _resolve_active_farm_coords()

    cache_key = f"{round(lat, 3)}:{round(lon, 3)}"
    now_ts = time.monotonic()
    with _lock:
        cached = _weather_cache.get(cache_key)
        if not force_refresh and cached and (now_ts - cached[0]) < _CACHE_TTL_SEC:
            return cached[1]

    try:
        data = _fetch_open_meteo_by_coords(
            latitude=lat,
            longitude=lon,
            location_label=loc_label,
        )
        with _lock:
            _weather_cache[cache_key] = (now_ts, data)
        return data
    except Exception as exc:
        return {
            "status": "error",
            "available": False,
            "error": f"Unable to fetch live weather from Open-Meteo: {exc}",
            "location": loc_label,
            "latitude": round(lat, 4),
            "longitude": round(lon, 4),
            "source": "open_meteo_unavailable",
            "provider": "Open-Meteo Free Weather API",
            "attribution": OPEN_METEO_ATTRIBUTION,
            "attribution_url": "https://open-meteo.com/",
            "current": None,
            "forecast_24h": None,
            "hourly": [],
            "daily": [],
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }


def generate_weather_alerts(
    weather_data: dict[str, Any],
    *,
    selected_crop: str = "Tomato",
    soil_moisture: float | None = None,
    moisture_trigger: float = 42.0,
) -> list[dict[str, str]]:
    """Generate actionable Critical / Warning / Information weather & crop risk alerts."""
    if not weather_data or not weather_data.get("available") or not weather_data.get("current"):
        return [
            {
                "severity": "warning",
                "category": "weather",
                "title": "Live Weather Feed Unavailable",
                "message": str(
                    weather_data.get("error")
                    or "Open-Meteo forecast could not be reached. Check internet connectivity."
                ),
            }
        ]

    cur = weather_data["current"]
    fc24 = weather_data.get("forecast_24h") or {}
    daily = weather_data.get("daily") or []

    temp_c = float(cur.get("temp_c", 28.0))
    tmax = float(fc24.get("max_temp_c", cur.get("max_temp_c", temp_c)))
    tmin = float(fc24.get("min_temp_c", cur.get("min_temp_c", temp_c)))
    humidity = float(cur.get("humidity_percent", 60))
    wind = float(cur.get("wind_speed_kmh", 0.0))
    rain_mm = float(fc24.get("expected_rain_mm", 0.0))
    rain_prob = float(fc24.get("rain_probability_percent", 0.0))
    cur_code = int(cur.get("weather_code", 0) or 0)
    next3_rain = sum(float(d.get("precipitation_mm", 0.0)) for d in daily[:3])

    alerts: list[dict[str, str]] = []

    if rain_mm >= 20.0 or (rain_prob >= 75.0 and rain_mm >= 8.0) or cur_code in (65, 82, 95, 96, 99):
        sev = "critical" if rain_mm >= 35.0 or cur_code in (95, 96, 99) else "warning"
        alerts.append(
            {
                "severity": sev,
                "category": "weather",
                "title": "Heavy Rainfall Expected",
                "message": (
                    f"{rain_prob:.0f}% rain probability with ~{rain_mm:.1f} mm expected over 24h "
                    f"({next3_rain:.1f} mm across 3 days). Keep field drainage channels open and defer irrigation."
                ),
            }
        )

    if temp_c >= 36.0 or tmax >= 37.0:
        sev = "critical" if tmax >= 40.0 or temp_c >= 39.0 else "warning"
        alerts.append(
            {
                "severity": sev,
                "category": "weather",
                "title": "High Temperature Stress",
                "message": (
                    f"Temperature is {temp_c:.1f}°C (24h peak {tmax:.1f}°C). "
                    "High evapotranspiration accelerates root-zone drying — irrigate only at dawn/dusk."
                ),
            }
        )

    if humidity <= 32.0:
        alerts.append(
            {
                "severity": "warning",
                "category": "weather",
                "title": "Low Relative Humidity",
                "message": (
                    f"Relative humidity dropped to {humidity:.0f}%. Monitor blossom drop and consider mulching."
                ),
            }
        )

    if wind >= 28.0:
        sev = "critical" if wind >= 40.0 else "warning"
        alerts.append(
            {
                "severity": sev,
                "category": "weather",
                "title": "Strong Wind Advisory",
                "message": (
                    f"Wind speed at {wind:.1f} km/h. Avoid foliar pesticide spraying and inspect trellises/polyhouse venting."
                ),
            }
        )

    if soil_moisture is not None:
        if soil_moisture < moisture_trigger and rain_prob < 55.0 and rain_mm < 5.0:
            alerts.append(
                {
                    "severity": "warning" if soil_moisture >= 25.0 else "critical",
                    "category": "weather_irrigation",
                    "title": "Possible Irrigation Requirement",
                    "message": (
                        f"Soil moisture ({soil_moisture:.1f}%) is below {moisture_trigger:.0f}% threshold "
                        f"with low 24h rain likelihood ({rain_prob:.0f}%). Evaluate scheduled irrigation safely."
                    ),
                }
            )
        elif soil_moisture < moisture_trigger and (rain_prob >= 60.0 or rain_mm >= 5.0):
            alerts.append(
                {
                    "severity": "info",
                    "category": "weather_irrigation",
                    "title": "Rain-Assisted Irrigation Hold Recommended",
                    "message": (
                        f"Soil moisture is {soil_moisture:.1f}%, while {rain_prob:.0f}% rain chance ({rain_mm:.1f} mm) "
                        "allows safely delaying pump activation unless wilting drops below 20%."
                    ),
                }
            )

    crop_thermal_limits: dict[str, tuple[float, float, str]] = {
        "Tomato": (16.0, 34.0, "High heat (>34°C) reduces pollination and fruit set."),
        "Cabbage": (12.0, 27.0, "Warm temperatures (>27°C) impair head formation."),
        "Cauliflower": (12.0, 27.0, "Heat stress (>27°C) degrades curd quality."),
        "Potato": (12.0, 29.0, "High temperatures or heavy waterlogging risk tuber rot."),
        "Onion": (14.0, 35.0, "Excessive heavy rain increases neck-rot risk in bulbs."),
        "Capsicum": (16.0, 32.0, "Intense heat (>32°C) or wind stresses delicate stems."),
        "Beans": (15.0, 32.0, "Heavy winds (>28 km/h) or heat may shed blossoms."),
    }
    if selected_crop in crop_thermal_limits:
        c_min, c_max, crop_note = crop_thermal_limits[selected_crop]
        unfav_reasons: list[str] = []
        if tmax > c_max:
            unfav_reasons.append(f"peak temperature {tmax:.1f}°C exceeds {c_max:.0f}°C")
        if tmin < c_min:
            unfav_reasons.append(f"night low {tmin:.1f}°C falls below {c_min:.0f}°C")
        if rain_mm >= 25.0:
            unfav_reasons.append(f"heavy 24h rainfall ({rain_mm:.1f} mm)")
        if wind >= 30.0:
            unfav_reasons.append(f"strong winds ({wind:.1f} km/h)")
        if unfav_reasons:
            alerts.append(
                {
                    "severity": "warning",
                    "category": "crop_weather",
                    "title": f"Unfavourable Weather for {selected_crop}",
                    "message": f"Detected {', '.join(unfav_reasons)}. {crop_note}",
                }
            )

    if not alerts:
        alerts.append(
            {
                "severity": "info",
                "category": "weather",
                "title": "Favourable Field Weather",
                "message": (
                    f"Weather conditions around {weather_data['location']} ({temp_c:.1f}°C, {humidity:.0f}% RH, "
                    f"{wind:.1f} km/h wind) sit within safe bounds for {selected_crop}."
                ),
            }
        )

    return alerts
