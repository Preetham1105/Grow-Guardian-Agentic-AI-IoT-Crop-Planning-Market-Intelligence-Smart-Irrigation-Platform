from datetime import datetime, timedelta, timezone
from typing import List
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.entities import Alert, Farm, IrrigationHistory, SensorReading


def _recent_unacknowledged_exists(db: Session, farm_id: int, alert_type: str, hours: int = 2) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
    existing = (
        db.query(Alert)
        .filter(
            Alert.farm_id == farm_id,
            Alert.alert_type == alert_type,
            Alert.is_acknowledged == False,  # noqa: E712
            Alert.created_at >= cutoff,
        )
        .order_by(desc(Alert.created_at))
        .first()
    )
    return existing is not None


def _create_alert_if_new(
    db: Session,
    farm_id: int,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    metric_name: str,
    metric_value: float,
    threshold_value: float,
) -> Alert | None:
    if _recent_unacknowledged_exists(db, farm_id, alert_type):
        return None
    alert = Alert(
        farm_id=farm_id,
        alert_type=alert_type,
        severity=severity,
        title=title,
        message=message,
        metric_name=metric_name,
        metric_value=round(metric_value, 2),
        threshold_value=round(threshold_value, 2),
    )
    db.add(alert)
    return alert


def evaluate_farm_alerts(db: Session, farm: Farm, reading: SensorReading) -> List[Alert]:
    """Evaluate latest sensor reading and water usage thresholds to generate farm alerts."""
    created: List[Alert] = []

    # 1. Critical compound condition: very low moisture + high temperature
    if reading.soil_moisture < max(15.0, farm.moisture_min_threshold - 15.0) and reading.temperature > farm.temp_max_threshold:
        a = _create_alert_if_new(
            db,
            farm.id,
            alert_type="critical_condition",
            severity="critical",
            title="Critical Heat & Drought Stress Detected",
            message=(
                f"Soil moisture dropped to {reading.soil_moisture:.1f}% while temperature reached "
                f"{reading.temperature:.1f}°C. Immediate irrigation review and shading advised."
            ),
            metric_name="soil_moisture",
            metric_value=reading.soil_moisture,
            threshold_value=farm.moisture_min_threshold,
        )
        if a:
            created.append(a)

    # 2. Low soil moisture & irrigation required
    if reading.soil_moisture < farm.moisture_min_threshold:
        severity = "critical" if reading.soil_moisture < farm.moisture_min_threshold - 10.0 else "warning"
        a1 = _create_alert_if_new(
            db,
            farm.id,
            alert_type="low_moisture",
            severity=severity,
            title="Low Soil Moisture Alert",
            message=(
                f"Measured moisture ({reading.soil_moisture:.1f}%) is below farm minimum threshold "
                f"({farm.moisture_min_threshold:.1f}%)."
            ),
            metric_name="soil_moisture",
            metric_value=reading.soil_moisture,
            threshold_value=farm.moisture_min_threshold,
        )
        if a1:
            created.append(a1)

        a2 = _create_alert_if_new(
            db,
            farm.id,
            alert_type="irrigation_required",
            severity="warning",
            title="Irrigation Required",
            message=(
                f"Crop '{farm.current_crop}' needs scheduled irrigation to restore moisture above "
                f"{farm.moisture_min_threshold:.1f}%."
            ),
            metric_name="soil_moisture",
            metric_value=reading.soil_moisture,
            threshold_value=farm.moisture_min_threshold,
        )
        if a2:
            created.append(a2)

    # 3. High temperature
    if reading.temperature > farm.temp_max_threshold:
        a = _create_alert_if_new(
            db,
            farm.id,
            alert_type="high_temperature",
            severity="critical" if reading.temperature > farm.temp_max_threshold + 4.0 else "warning",
            title="High Ambient Temperature Alert",
            message=(
                f"Ambient temperature {reading.temperature:.1f}°C exceeds configured threshold "
                f"{farm.temp_max_threshold:.1f}°C."
            ),
            metric_name="temperature",
            metric_value=reading.temperature,
            threshold_value=farm.temp_max_threshold,
        )
        if a:
            created.append(a)

    # 4. Unsuitable soil pH
    if reading.soil_ph < farm.ph_min_threshold or reading.soil_ph > farm.ph_max_threshold:
        bound = farm.ph_min_threshold if reading.soil_ph < farm.ph_min_threshold else farm.ph_max_threshold
        direction = "acidic (low)" if reading.soil_ph < farm.ph_min_threshold else "alkaline (high)"
        a = _create_alert_if_new(
            db,
            farm.id,
            alert_type="unsuitable_ph",
            severity="warning",
            title="Unsuitable Soil pH Detected",
            message=(
                f"Soil pH is {reading.soil_ph:.2f} ({direction}), outside safe window "
                f"[{farm.ph_min_threshold:.1f}, {farm.ph_max_threshold:.1f}]."
            ),
            metric_name="soil_ph",
            metric_value=reading.soil_ph,
            threshold_value=bound,
        )
        if a:
            created.append(a)

    # 5. Excessive water usage (last 24h irrigation > 45% of tank capacity or > 3500 L/ha)
    day_ago = datetime.now(timezone.utc) - timedelta(hours=24)
    recent_runs = (
        db.query(IrrigationHistory)
        .filter(
            IrrigationHistory.farm_id == farm.id,
            IrrigationHistory.started_at >= day_ago,
            IrrigationHistory.pump_status.in_(["completed", "running"]),
        )
        .all()
    )
    total_24h_liters = sum(r.estimated_water_liters for r in recent_runs)
    daily_limit_liters = max(3000.0, farm.area_hectares * 2500.0)
    if total_24h_liters > daily_limit_liters:
        a = _create_alert_if_new(
            db,
            farm.id,
            alert_type="excessive_water_usage",
            severity="warning",
            title="Excessive 24h Water Consumption",
            message=(
                f"Estimated 24h irrigation reached {total_24h_liters:.0f} L, exceeding sustainable target "
                f"({daily_limit_liters:.0f} L). Check drip lines for leaks or over-irrigation."
            ),
            metric_name="water_24h_liters",
            metric_value=total_24h_liters,
            threshold_value=daily_limit_liters,
        )
        if a:
            created.append(a)

    # 6. Critically low water reserve
    if farm.water_available_liters < farm.water_tank_capacity_liters * 0.15:
        a = _create_alert_if_new(
            db,
            farm.id,
            alert_type="critical_condition",
            severity="critical",
            title="Critically Low Water Tank Reserve",
            message=(
                f"Available reservoir water is {farm.water_available_liters:.0f} L "
                f"(<15% of {farm.water_tank_capacity_liters:.0f} L capacity). Refill reservoir soon."
            ),
            metric_name="water_available_liters",
            metric_value=farm.water_available_liters,
            threshold_value=farm.water_tank_capacity_liters * 0.15,
        )
        if a:
            created.append(a)

    if created:
        db.commit()
        for item in created:
            db.refresh(item)
    return created
