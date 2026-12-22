from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_farm
from app.core.database import get_db
from app.models.entities import Alert, Farm, User
from app.schemas.alert import AlertOut
from app.services.alert_service import evaluate_farm_alerts
from app.services.iot_service import get_latest_reading


router = APIRouter(prefix="/api/alerts", tags=["Alerts & Notifications"])


@router.get("/{farm_id}", response_model=List[AlertOut])
def list_alerts(
    include_acknowledged: bool = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    q = db.query(Alert).filter(Alert.farm_id == farm.id)
    if not include_acknowledged:
        q = q.filter(Alert.is_acknowledged == False)  # noqa: E712
    return q.order_by(desc(Alert.created_at)).limit(limit).all()


@router.post("/{farm_id}/evaluate", response_model=List[AlertOut])
def evaluate_alerts_now(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    latest = get_latest_reading(db, farm.id)
    if not latest:
        return []
    return evaluate_farm_alerts(db, farm, latest)


@router.post("/{alert_id}/acknowledge", response_model=AlertOut)
def acknowledge_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found.")
    farm = db.query(Farm).filter(Farm.id == alert.farm_id).first()
    if farm and farm.owner_id != current_user.id and current_user.role != "agronomist":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized.")
    alert.is_acknowledged = True
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert
