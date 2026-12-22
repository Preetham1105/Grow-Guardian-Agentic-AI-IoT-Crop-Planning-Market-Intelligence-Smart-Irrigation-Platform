import csv
import io
from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.core.firebase_client import rtdb
from app.services.iot_service import get_sensor_history
from app.services.pump_service import list_irrigation_history
from app.services.resource_service import get_resource_optimization_report


router = APIRouter(prefix="/api/resources", tags=["Resource Optimization & Reports"])


@router.get("/optimization")
def resource_optimization(farm_id: str = Query(default="farm-mandya-01")):
    return get_resource_optimization_report(farm_id)


@router.get("/reports")
def full_reports(farm_id: str = Query(default="farm-mandya-01")):
    opt = get_resource_optimization_report(farm_id)
    sensors = get_sensor_history(farm_id, limit=50)
    irrigation = list_irrigation_history(farm_id, limit=40)
    raw_decisions = rtdb.get(f"ai_decisions/{farm_id}") or {}
    decisions = [v for v in raw_decisions.values() if isinstance(v, dict)] if isinstance(raw_decisions, dict) else []
    decisions.sort(key=lambda r: r.get("created_at", ""), reverse=True)

    return {
        "optimization": opt,
        "recent_sensors": [s.model_dump() for s in sensors[-20:]],
        "irrigation_logs": [i.model_dump() for i in irrigation],
        "ai_decisions": decisions[:15],
    }


@router.get("/export-csv")
def export_farm_csv(farm_id: str = Query(default="farm-mandya-01")):
    sensors = get_sensor_history(farm_id, limit=200)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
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
        ]
    )
    for s in sensors:
        writer.writerow(
            [
                s.recorded_at,
                s.source,
                s.data_type,
                s.soil_moisture,
                s.temperature,
                s.humidity,
                s.soil_ph,
                s.light_intensity or "",
                s.nitrogen,
                s.phosphorus,
                s.potassium,
            ]
        )
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=grow_guardian_{farm_id}_report.csv"},
    )
