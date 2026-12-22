"""
Idempotent Firebase RTDB / Local Mirror Seeder.
Seeds only IoT telemetry baselines (marked clearly as simulated), pump defaults, farm profile,
and initial alert notices. NEVER seeds fabricated vegetable market prices.
"""
import math
from datetime import datetime, timedelta, timezone

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.schemas.models import FarmProfile, PumpControlState


def ensure_seeded(farm_id: str = "farm-mandya-01") -> dict:
    seeded_items = []
    now = datetime.now(timezone.utc)

    if not isinstance(rtdb.get("farm"), dict):
        farm = FarmProfile(farmId=farm_id)
        rtdb.set("farm", farm.model_dump())
        seeded_items.append("farm")

    if not isinstance(rtdb.get("controls"), dict):
        controls = PumpControlState(
            mode="Auto",
            pumpOn=False,
            emergencyStop=False,
            safetyAuthorized=False,
            maxRuntimeMinutes=settings.DEFAULT_MAX_PUMP_RUNTIME_MINUTES,
            isSimulated=settings.ENABLE_IOT_SIMULATOR,
            hardwareConnected=False,
            lastReason="Initialized in safe Automatic OFF mode.",
            updatedAt=now.isoformat(),
        )
        rtdb.set("controls", controls.model_dump())
        seeded_items.append("controls")

    if not isinstance(rtdb.get("crop_information"), dict):
        planted = (now - timedelta(days=21)).isoformat()
        rtdb.set(
            "crop_information",
            {
                "cropName": "Tomato",
                "variety": "Arka Vikas",
                "growthStage": "Vegetative",
                "plantedAt": planted,
                "daysInCycle": 21,
                "expectedHarvestDays": 75,
                "moistureMinThreshold": 40.0,
                "moistureTarget": 65.0,
            },
        )
        seeded_items.append("crop_information")

    existing_hist = rtdb.get(f"sensor_history/{farm_id}")
    if not isinstance(existing_hist, dict) or len(existing_hist) == 0:
        last_doc = None
        for idx in range(12):
            ts = now - timedelta(minutes=(11 - idx) * 15)
            phase = idx / 12.0 * math.pi
            moisture = round(48.5 - idx * 0.45 + 1.2 * math.sin(phase), 2)
            temp = round(25.2 + 2.6 * math.sin(phase), 2)
            hum = round(68.0 - 5.5 * math.sin(phase), 2)
            ph = round(6.45 + 0.05 * math.cos(phase), 2)
            doc = {
                "farm_id": farm_id,
                "device_id": "esp32-gg-01-sim",
                "soil_moisture": moisture,
                "temperature": temp,
                "humidity": hum,
                "soil_ph": ph,
                "nitrogen": None,
                "phosphorus": None,
                "potassium": None,
                "rainfall": 72.0,
                "source": "simulation",
                "data_type": "simulated",
                "recorded_at": ts.isoformat(),
            }
            key = rtdb.push(f"sensor_history/{farm_id}", doc)
            doc["id"] = key
            last_doc = doc

        if last_doc:
            rtdb.set(
                "sensors",
                {
                    **last_doc,
                    "soilMoisture": last_doc["soil_moisture"],
                    "soilPh": last_doc["soil_ph"],
                    "dataType": "simulated",
                    "deviceId": last_doc["device_id"],
                    "recordedAt": last_doc["recorded_at"],
                },
            )
        seeded_items.append("sensor_history")

    existing_irr = rtdb.get(f"irrigation_history/{farm_id}")
    if not isinstance(existing_irr, dict) or len(existing_irr) == 0:
        sample_runs = [
            {
                "mode": "Auto",
                "trigger_source": "auto_threshold",
                "action": "on",
                "pump_type": "simulated",
                "safety_authorized": True,
                "duration_minutes": 14.0,
                "estimated_water_liters": 490.0,
                "moisture_before": 37.8,
                "moisture_after": 65.2,
                "status": "completed",
                "notes": "Auto irrigation restored field moisture to target 65%.",
                "started_at": (now - timedelta(hours=18)).isoformat(),
                "ended_at": (now - timedelta(hours=17, minutes=46)).isoformat(),
            },
            {
                "mode": "Manual",
                "trigger_source": "manual_authorized",
                "action": "on",
                "pump_type": "simulated",
                "safety_authorized": True,
                "duration_minutes": 8.5,
                "estimated_water_liters": 297.5,
                "moisture_before": 41.2,
                "moisture_after": 58.6,
                "status": "completed",
                "notes": "Fertilizer incorporation watering authorized by farmer.",
                "started_at": (now - timedelta(hours=6)).isoformat(),
                "ended_at": (now - timedelta(hours=5, minutes=51)).isoformat(),
            },
        ]
        for run in sample_runs:
            rtdb.push(f"irrigation_history/{farm_id}", run)
        seeded_items.append("irrigation_history")

    existing_alerts = rtdb.get(f"alerts/{farm_id}")
    if not isinstance(existing_alerts, dict) or len(existing_alerts) == 0:
        rtdb.push(
            f"alerts/{farm_id}",
            {
                "alert_type": "system_notice",
                "severity": "info",
                "title": "Simulation Telemetry & Live Mandi Feed Active",
                "message": (
                    "Soil moisture, DHT22 & pH sensors are running in simulation mode until ESP32 connects. "
                    "Vegetable market prices are fetched live from api.dharun.dev."
                ),
                "metric_name": "soil_moisture",
                "metric_value": 44.0,
                "threshold_value": 40.0,
                "is_acknowledged": False,
                "created_at": now.isoformat(),
                "acknowledged_at": None,
            },
        )
        seeded_items.append("alerts")

    return {"seeded": seeded_items, "timestamp": now.isoformat()}
