from fastapi import APIRouter, HTTPException, Query, status

from app.services.alert_service import (
    acknowledge_alert,
    evaluate_sensor_and_system_alerts,
    list_alerts,
)
from app.services.iot_service import get_farm_profile, get_latest_sensor
from app.services.pump_service import get_pump_state


router = APIRouter(prefix="/api/alerts", tags=["Alerts & Notifications"])


@router.get("")
def get_alerts(
    farm_id: str = Query(default="farm-mandya-01"),
    include_acknowledged: bool = Query(default=True),
):
    alerts = list_alerts(farm_id, include_acknowledged=include_acknowledged)
    return {"alerts": [a.model_dump() for a in alerts]}


@router.post("/evaluate")
def evaluate_alerts_now(farm_id: str = Query(default="farm-mandya-01")):
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    pump = get_pump_state(farm_id)
    created = evaluate_sensor_and_system_alerts(farm, latest, pump)
    return {"created": [a.model_dump() for a in created]}


@router.post("/{alert_id}/acknowledge")
def ack_alert(alert_id: str, farm_id: str = Query(default="farm-mandya-01")):
    updated = acknowledge_alert(farm_id, alert_id)
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    return {"alert": updated.model_dump()}
