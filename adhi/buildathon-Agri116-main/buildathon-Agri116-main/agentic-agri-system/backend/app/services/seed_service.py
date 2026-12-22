from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.entities import (
    AgentDecision,
    Alert,
    Farm,
    IrrigationHistory,
    SensorReading,
    User,
)
from app.ml.crop_predictor import predict_crop_recommendation


def seed_initial_data_if_empty(db: Session) -> dict:
    """Populate realistic sample user, farm, historical telemetry, irrigation logs, and alerts if DB has no users."""
    existing_user = db.query(User).first()
    if existing_user:
        return {"seeded": False, "message": "Database already contains data."}

    demo_user = User(
        full_name="Aarav Patel (Demo Farmer)",
        email="farmer@agriai.local",
        hashed_password=hash_password("Farmer@123"),
        role="farmer",
    )
    db.add(demo_user)
    db.flush()

    farm = Farm(
        owner_id=demo_user.id,
        name="GreenValley Precision Plot A",
        location_name="Mysuru, Karnataka",
        latitude=12.2958,
        longitude=76.6394,
        area_hectares=2.5,
        soil_type="Red Loamy",
        current_crop="rice",
        water_tank_capacity_liters=10000.0,
        water_available_liters=7450.0,
        moisture_min_threshold=38.0,
        moisture_max_threshold=78.0,
        temp_max_threshold=35.0,
        ph_min_threshold=5.5,
        ph_max_threshold=7.6,
        simulation_enabled=True,
        pump_safety_armed=False,
        pump_active=False,
        esp32_device_id="esp32-node-01",
    )
    db.add(farm)
    db.flush()

    now = datetime.now(timezone.utc)
    sample_points = [
        # hours_ago, moisture, temp, hum, ph, lux, n, p, k, rain, water
        (12, 49.5, 22.4, 74.0, 6.45, 120.0, 82.0, 48.0, 41.0, 195.0, 7950.0),
        (10, 47.2, 23.8, 70.5, 6.48, 8400.0, 81.5, 47.8, 40.8, 195.0, 7950.0),
        (8, 44.1, 26.9, 64.0, 6.50, 32500.0, 81.0, 47.5, 40.5, 195.0, 7950.0),
        (6, 40.3, 30.2, 57.0, 6.47, 56000.0, 80.5, 47.2, 40.2, 195.0, 7950.0),
        (4, 36.2, 31.6, 54.0, 6.46, 48000.0, 79.8, 46.9, 40.0, 195.0, 7950.0),
        (2, 43.8, 28.4, 61.5, 6.51, 21000.0, 79.5, 46.8, 39.8, 195.0, 7450.0),
        (0, 41.6, 26.8, 66.0, 6.52, 14500.0, 79.0, 46.5, 39.5, 195.0, 7450.0),
    ]
    for hrs_ago, moist, temp, hum, ph, lux, n, p, k, rain, water in sample_points:
        db.add(
            SensorReading(
                farm_id=farm.id,
                soil_moisture=moist,
                temperature=temp,
                humidity=hum,
                soil_ph=ph,
                light_intensity=lux,
                nitrogen=n,
                phosphorus=p,
                potassium=k,
                rainfall_mm=rain,
                water_available_liters=water,
                source="simulation",
                data_type="simulated",
                device_id="esp32-node-01-sim",
                recorded_at=now - timedelta(hours=hrs_ago),
            )
        )

    db.add(
        IrrigationHistory(
            farm_id=farm.id,
            authorized_by_user_id=demo_user.id,
            trigger_source="manual_authorized",
            recommended_duration_minutes=12,
            actual_duration_minutes=12,
            estimated_water_liters=500.0,
            soil_moisture_before=36.2,
            soil_moisture_after=43.8,
            pump_status="completed",
            pump_mode="simulated",
            safety_verified=True,
            notes="Precision midday drip irrigation verified via safety interlock.",
            started_at=now - timedelta(hours=3),
            ended_at=now - timedelta(hours=2, minutes=48),
        )
    )

    db.add(
        Alert(
            farm_id=farm.id,
            alert_type="low_moisture",
            severity="warning",
            title="Historical Moisture Dip Resolved",
            message="Soil moisture dipped to 36.2% earlier today and recovered to 43.8% after authorized irrigation.",
            metric_name="soil_moisture",
            metric_value=36.2,
            threshold_value=38.0,
            is_acknowledged=True,
            acknowledged_at=now - timedelta(hours=2),
            created_at=now - timedelta(hours=4),
        )
    )

    ml_pred = predict_crop_recommendation(79.0, 46.5, 39.5, 26.8, 66.0, 6.52, 195.0)
    db.add(
        AgentDecision(
            farm_id=farm.id,
            trigger_mode="seeded_baseline",
            ollama_used=False,
            llm_model="structured-tool-pipeline",
            tools_invoked_json=[],
            anomaly_detected=False,
            recommended_crop=ml_pred["recommended_crop"],
            irrigation_needed=False,
            recommended_irrigation_minutes=0,
            estimated_water_liters=0.0,
            fertilizer_action="Primary NPK levels align with rice targets; hold chemical additions.",
            summary_reasoning=(
                f"Initial baseline evaluation: Moisture 41.6% is safe above 38.0% threshold; "
                f"ML model recommends {ml_pred['recommended_crop']} ({ml_pred['confidence_score']}% confidence)."
            ),
            raw_tool_outputs_json={"crop": ml_pred},
        )
    )

    db.commit()
    return {"seeded": True, "demo_email": "farmer@agriai.local", "farm_id": farm.id}
