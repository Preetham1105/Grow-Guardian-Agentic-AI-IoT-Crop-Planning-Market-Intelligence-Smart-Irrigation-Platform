from datetime import datetime, timedelta, timezone

from app.core.firebase_client import rtdb
from app.data.crop_catalog import VEGETABLE_CATALOG
from app.schemas.models import FarmProfile, PumpControlState
from app.services.market_service import _ensure_historical_cache_seeded


def seed_firebase_if_empty() -> dict:
    """Populate initial Grow Guardian structures across all Firebase RTDB collections if missing."""
    farm_id = "farm-mandya-01"
    existing_farm = rtdb.get(f"farms/{farm_id}")
    if isinstance(existing_farm, dict):
        # Ensure crop catalog & historical prices are also present
        _ensure_historical_cache_seeded()
        if not rtdb.get("crop_information"):
            rtdb.set("crop_information", VEGETABLE_CATALOG)
        return {"seeded": False, "message": "Grow Guardian RTDB already initialized."}

    now = datetime.now(timezone.utc)
    rtdb.set(
        "users/demo-farmer-01",
        {
            "uid": "demo-farmer-01",
            "full_name": "Ramesh Gowda",
            "email": "polyhouse299@gmail.com",
            "location": "Mandya, Karnataka",
            "role": "farmer",
            "created_at": now.isoformat(),
        },
    )

    farm = FarmProfile(farm_id=farm_id)
    rtdb.set(f"farms/{farm_id}", farm.model_dump())

    rtdb.set("crop_information", VEGETABLE_CATALOG)

    pump = PumpControlState(
        farm_id=farm_id,
        mode="auto",
        pump_on=False,
        is_simulated=True,
        hardware_connected=False,
        safety_authorized=False,
        emergency_stop=False,
        max_runtime_minutes=25,
        last_reason="Initialized in safe Automatic OFF mode.",
        updated_at=now.isoformat(),
    )
    rtdb.set(f"pump_controls/{farm_id}", pump.model_dump())

    # Seed realistic 8-point sensor history
    points = [
        (10, 48.2, 23.4, 71.0, 6.48, 1200.0),
        (8,  45.8, 25.1, 67.5, 6.50, 18500.0),
        (6,  43.1, 28.4, 61.0, 6.51, 44000.0),
        (4,  39.4, 30.8, 56.5, 6.49, 51000.0),
        (2,  46.5, 29.2, 60.0, 6.52, 28000.0),
        (0,  44.3, 27.6, 64.5, 6.50, 16500.0),
    ]
    latest_doc = None
    for hrs, m, t, h, ph, lux in points:
        ts = (now - timedelta(hours=hrs)).isoformat()
        doc = {
            "farm_id": farm_id,
            "device_id": "esp32-gg-01-sim",
            "soil_moisture": m,
            "temperature": t,
            "humidity": h,
            "soil_ph": ph,
            "light_intensity": lux,
            "nitrogen": 84.0,
            "phosphorus": 52.0,
            "potassium": 56.0,
            "rainfall_mm": 68.0,
            "source": "simulation",
            "data_type": "simulated",
            "recorded_at": ts,
        }
        key = rtdb.push(f"sensor_readings/{farm_id}", doc)
        doc["id"] = key
        latest_doc = doc

    if latest_doc:
        rtdb.set(f"sensor_latest/{farm_id}", latest_doc)

    rtdb.push(
        f"irrigation_history/{farm_id}",
        {
            "farm_id": farm_id,
            "mode": "auto",
            "trigger_source": "auto_threshold",
            "action": "on",
            "pump_mode": "simulated",
            "safety_authorized": True,
            "duration_minutes": 10.0,
            "estimated_water_liters": 350.0,
            "moisture_before": 37.5,
            "moisture_after": 46.5,
            "status": "completed",
            "notes": "Seeded precision drip run stopped automatically at target threshold.",
            "started_at": (now - timedelta(hours=3)).isoformat(),
            "ended_at": (now - timedelta(hours=2, minutes=50)).isoformat(),
        },
    )

    rtdb.push(
        f"alerts/{farm_id}",
        {
            "farm_id": farm_id,
            "alert_type": "crop_planning_recommendation",
            "severity": "info",
            "title": "Mandya Market Opportunity Ready",
            "message": "Run AI Crop Selection to compare Tomato, Beans, and Capsicum profitability for your soil profile.",
            "metric_name": "market_opportunity",
            "metric_value": 1.0,
            "threshold_value": 1.0,
            "is_acknowledged": False,
            "created_at": now.isoformat(),
            "acknowledged_at": None,
        },
    )

    _ensure_historical_cache_seeded()
    return {"seeded": True, "farm_id": farm_id}
