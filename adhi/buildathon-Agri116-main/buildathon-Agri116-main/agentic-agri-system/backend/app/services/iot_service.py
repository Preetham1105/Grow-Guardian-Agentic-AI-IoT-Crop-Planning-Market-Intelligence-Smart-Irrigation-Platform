import math
import random
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.entities import Farm, SensorReading
from app.schemas.iot import SensorIngestPayload
from app.services.alert_service import evaluate_farm_alerts


def ingest_sensor_reading(db: Session, farm: Farm, payload: SensorIngestPayload) -> SensorReading:
    """Persist validated sensor reading from ESP32 or simulator and trigger alert rules."""
    water_val = (
        payload.water_available_liters
        if payload.water_available_liters is not None
        else farm.water_available_liters
    )
    water_val = min(max(0.0, water_val), farm.water_tank_capacity_liters)

    data_type = "measured" if payload.source == "esp32" else ("simulated" if payload.source == "simulation" else "measured")

    reading = SensorReading(
        farm_id=farm.id,
        soil_moisture=round(payload.soil_moisture, 2),
        temperature=round(payload.temperature, 2),
        humidity=round(payload.humidity, 2),
        soil_ph=round(payload.soil_ph, 2),
        light_intensity=round(payload.light_intensity, 1),
        nitrogen=round(payload.nitrogen, 1),
        phosphorus=round(payload.phosphorus, 1),
        potassium=round(payload.potassium, 1),
        rainfall_mm=round(payload.rainfall_mm, 2),
        water_available_liters=round(water_val, 1),
        source=payload.source,
        data_type=data_type,
        device_id=payload.device_id,
    )
    farm.water_available_liters = reading.water_available_liters
    db.add(reading)
    db.commit()
    db.refresh(reading)

    evaluate_farm_alerts(db, farm, reading)
    return reading


def generate_simulated_reading(db: Session, farm: Farm) -> SensorReading:
    """
    Generate realistic IoT sensor telemetry driven by diurnal temperature/solar cycles,
    evapotranspiration drying, and simulated pump hydration when pump_active is true.
    """
    latest: Optional[SensorReading] = (
        db.query(SensorReading)
        .filter(SensorReading.farm_id == farm.id)
        .order_by(desc(SensorReading.recorded_at))
        .first()
    )

    now = datetime.now()
    hour = now.hour + now.minute / 60.0
    # Solar curve peaking around 13:00
    solar_factor = max(0.0, math.sin(((hour - 6.0) / 12.0) * math.pi)) if 6.0 <= hour <= 18.0 else 0.0

    if latest:
        prev_moisture = latest.soil_moisture
        prev_temp = latest.temperature
        prev_hum = latest.humidity
        prev_ph = latest.soil_ph
        prev_n = latest.nitrogen
        prev_p = latest.phosphorus
        prev_k = latest.potassium
        prev_rain = latest.rainfall_mm
    else:
        prev_moisture = 46.0
        prev_temp = 26.5
        prev_hum = 62.0
        prev_ph = 6.5
        prev_n = 78.0
        prev_p = 44.0
        prev_k = 42.0
        prev_rain = 110.0

    # Target diurnal ambient temperature (21°C night -> 32°C afternoon)
    target_temp = 21.5 + 10.5 * solar_factor + random.uniform(-0.6, 0.6)
    new_temp = max(12.0, min(44.0, prev_temp * 0.7 + target_temp * 0.3))

    # Humidity inversely tracks daytime heating
    target_hum = 78.0 - 28.0 * solar_factor + random.uniform(-1.5, 1.5)
    new_hum = max(22.0, min(95.0, prev_hum * 0.7 + target_hum * 0.3))

    # Soil moisture slowly dries with heat/sun unless pump is running
    if farm.pump_active and farm.pump_safety_armed:
        moisture_delta = random.uniform(2.5, 4.2)
        water_used = random.uniform(25.0, 45.0)
        farm.water_available_liters = max(0.0, farm.water_available_liters - water_used)
    else:
        evap_loss = (0.25 + 0.45 * solar_factor) + max(0.0, (new_temp - 28.0) * 0.05)
        moisture_delta = -evap_loss + random.uniform(-0.2, 0.15)

    new_moisture = max(12.0, min(92.0, prev_moisture + moisture_delta))

    # Soil pH drifts gently within realistic band
    new_ph = max(4.5, min(8.6, prev_ph + random.uniform(-0.04, 0.04)))

    # Light intensity (lux) matches solar factor + slight cloud variation
    new_light = (
        max(0.0, 68000.0 * solar_factor * random.uniform(0.85, 1.05))
        if solar_factor > 0
        else random.uniform(8.0, 45.0)
    )

    # Slight NPK uptake drift
    new_n = max(15.0, min(160.0, prev_n + random.uniform(-0.35, 0.15)))
    new_p = max(10.0, min(140.0, prev_p + random.uniform(-0.2, 0.1)))
    new_k = max(10.0, min(200.0, prev_k + random.uniform(-0.2, 0.1)))

    payload = SensorIngestPayload(
        farm_id=farm.id,
        device_id=f"{farm.esp32_device_id}-sim",
        soil_moisture=round(new_moisture, 2),
        temperature=round(new_temp, 2),
        humidity=round(new_hum, 2),
        soil_ph=round(new_ph, 2),
        light_intensity=round(new_light, 1),
        nitrogen=round(new_n, 1),
        phosphorus=round(new_p, 1),
        potassium=round(new_k, 1),
        rainfall_mm=round(prev_rain, 1),
        water_available_liters=round(farm.water_available_liters, 1),
        source="simulation",
    )
    return ingest_sensor_reading(db, farm, payload)


def get_latest_reading(db: Session, farm_id: int) -> Optional[SensorReading]:
    return (
        db.query(SensorReading)
        .filter(SensorReading.farm_id == farm_id)
        .order_by(desc(SensorReading.recorded_at), desc(SensorReading.id))
        .first()
    )


def get_reading_history(db: Session, farm_id: int, limit: int = 50) -> List[SensorReading]:
    rows = (
        db.query(SensorReading)
        .filter(SensorReading.farm_id == farm_id)
        .order_by(desc(SensorReading.recorded_at), desc(SensorReading.id))
        .limit(limit)
        .all()
    )
    return list(reversed(rows))
