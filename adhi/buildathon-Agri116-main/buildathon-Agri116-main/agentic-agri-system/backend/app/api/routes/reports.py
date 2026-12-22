import csv
import io
from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_owned_farm
from app.core.database import get_db
from app.models.entities import (
    AgentDecision,
    CropRecommendation,
    Farm,
    IrrigationHistory,
    SensorReading,
)
from app.services.fertilizer_service import compute_resource_report


router = APIRouter(prefix="/api/reports", tags=["Reports & Analytics"])


@router.get("/{farm_id}/summary")
def get_reports_summary(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    resource = compute_resource_report(db, farm)
    recent_sensors = (
        db.query(SensorReading)
        .filter(SensorReading.farm_id == farm.id)
        .order_by(desc(SensorReading.recorded_at))
        .limit(30)
        .all()
    )
    recent_irrigation = (
        db.query(IrrigationHistory)
        .filter(IrrigationHistory.farm_id == farm.id)
        .order_by(desc(IrrigationHistory.started_at))
        .limit(15)
        .all()
    )
    recent_crops = (
        db.query(CropRecommendation)
        .filter(CropRecommendation.farm_id == farm.id)
        .order_by(desc(CropRecommendation.created_at))
        .limit(10)
        .all()
    )
    recent_decisions = (
        db.query(AgentDecision)
        .filter(AgentDecision.farm_id == farm.id)
        .order_by(desc(AgentDecision.created_at))
        .limit(10)
        .all()
    )

    avg_moisture = (
        round(sum(s.soil_moisture for s in recent_sensors) / len(recent_sensors), 1)
        if recent_sensors
        else 0.0
    )
    avg_temp = (
        round(sum(s.temperature for s in recent_sensors) / len(recent_sensors), 1)
        if recent_sensors
        else 0.0
    )
    avg_ph = (
        round(sum(s.soil_ph for s in recent_sensors) / len(recent_sensors), 2)
        if recent_sensors
        else 0.0
    )

    return {
        "resource_report": resource,
        "averages": {
            "avg_soil_moisture": avg_moisture,
            "avg_temperature": avg_temp,
            "avg_soil_ph": avg_ph,
            "samples_analyzed": len(recent_sensors),
        },
        "recent_irrigation": [
            {
                "id": r.id,
                "started_at": r.started_at,
                "duration_min": r.actual_duration_minutes,
                "water_liters": r.estimated_water_liters,
                "status": r.pump_status,
                "safety_verified": r.safety_verified,
            }
            for r in recent_irrigation
        ],
        "recent_crop_recommendations": [
            {
                "id": c.id,
                "crop": c.recommended_crop,
                "confidence": c.confidence_score,
                "created_at": c.created_at,
            }
            for c in recent_crops
        ],
        "recent_agent_decisions": [
            {
                "id": d.id,
                "crop": d.recommended_crop,
                "irrigation_needed": d.irrigation_needed,
                "ollama_used": d.ollama_used,
                "created_at": d.created_at,
            }
            for d in recent_decisions
        ],
    }


@router.get("/{farm_id}/export-csv")
def export_sensor_csv(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(SensorReading)
        .filter(SensorReading.farm_id == farm.id)
        .order_by(desc(SensorReading.recorded_at))
        .limit(500)
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "recorded_at",
            "source",
            "data_type",
            "soil_moisture_pct",
            "temperature_c",
            "humidity_pct",
            "soil_ph",
            "light_lux",
            "nitrogen",
            "phosphorus",
            "potassium",
            "rainfall_mm",
            "water_available_liters",
        ]
    )
    for r in rows:
        writer.writerow(
            [
                r.id,
                r.recorded_at.isoformat(),
                r.source,
                r.data_type,
                r.soil_moisture,
                r.temperature,
                r.humidity,
                r.soil_ph,
                r.light_intensity,
                r.nitrogen,
                r.phosphorus,
                r.potassium,
                r.rainfall_mm,
                r.water_available_liters,
            ]
        )

    buf.seek(0)
    filename = f"farm_{farm.id}_sensor_report.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
