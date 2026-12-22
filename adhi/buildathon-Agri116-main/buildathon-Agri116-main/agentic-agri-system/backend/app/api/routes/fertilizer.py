from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_owned_farm
from app.core.database import get_db
from app.models.entities import Farm, FertilizerRecommendation
from app.schemas.fertilizer import FertilizerAnalysisOut, ResourceReportOut
from app.services.fertilizer_service import analyze_fertilizer_needs, compute_resource_report
from app.services.iot_service import get_latest_reading


router = APIRouter(prefix="/api/fertilizer", tags=["Fertilizer & Resource Optimization"])


@router.post("/{farm_id}/analyze", response_model=FertilizerAnalysisOut)
def run_fertilizer_analysis(
    crop: Optional[str] = Query(default=None),
    persist: bool = Query(default=True),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    latest = get_latest_reading(db, farm.id)
    return analyze_fertilizer_needs(db, farm, latest, crop_override=crop, persist=persist)


@router.get("/{farm_id}/history")
def fertilizer_history(
    limit: int = Query(default=20, ge=1, le=100),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    rows: List[FertilizerRecommendation] = (
        db.query(FertilizerRecommendation)
        .filter(FertilizerRecommendation.farm_id == farm.id)
        .order_by(desc(FertilizerRecommendation.created_at))
        .limit(limit)
        .all()
    )
    return [
        {
            "id": r.id,
            "farm_id": r.farm_id,
            "crop_name": r.crop_name,
            "current_npk": {"N": r.current_n, "P": r.current_p, "K": r.current_k},
            "target_npk": {"N": r.target_n, "P": r.target_p, "K": r.target_k},
            "deficient_nutrients": r.deficient_nutrients_json,
            "recommendations": r.recommendations_json,
            "wastage_reduction_tips": r.wastage_reduction_tips_json,
            "estimated_wastage_reduction_pct": r.estimated_wastage_reduction_pct,
            "data_type": r.data_type,
            "created_at": r.created_at,
        }
        for r in rows
    ]


@router.get("/{farm_id}/resource-report", response_model=ResourceReportOut)
def resource_report(
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    return compute_resource_report(db, farm)
