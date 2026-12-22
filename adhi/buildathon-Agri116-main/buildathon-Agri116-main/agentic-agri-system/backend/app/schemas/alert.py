from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class AlertOut(BaseModel):
    id: int
    farm_id: int
    alert_type: str
    severity: str
    title: str
    message: str
    metric_name: str
    metric_value: float
    threshold_value: float
    is_acknowledged: bool
    acknowledged_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}
