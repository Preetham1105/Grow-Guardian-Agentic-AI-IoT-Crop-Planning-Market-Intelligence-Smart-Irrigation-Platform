from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_farm
from app.core.database import get_db
from app.ml.crop_predictor import get_model_metadata, predict_crop_recommendation
from app.models.entities import CropRecommendation, Farm, User
from app.schemas.crop import CropModelInfo, CropRecommendRequest, CropRecommendResponse


router = APIRouter(prefix="/api/crops", tags=["AI Crop Recommendation"])


@router.get("/model-info", response_model=CropModelInfo)
def model_info():
    return get_model_metadata()


@router.post("/recommend", response_model=CropRecommendResponse, status_code=status.HTTP_201_CREATED)
def recommend_crop(
    payload: CropRecommendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_farm: Farm | None = None
    if payload.farm_id is not None:
        target_farm = db.query(Farm).filter(Farm.id == payload.farm_id).first()
        if not target_farm:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Farm not found.")
        if target_farm.owner_id != current_user.id and current_user.role != "agronomist":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this farm.")
    else:
        target_farm = db.query(Farm).filter(Farm.owner_id == current_user.id).first()

    prediction = predict_crop_recommendation(
        nitrogen=payload.nitrogen,
        phosphorus=payload.phosphorus,
        potassium=payload.potassium,
        temperature=payload.temperature,
        humidity=payload.humidity,
        soil_ph=payload.soil_ph,
        rainfall=payload.rainfall,
    )

    rec_id = None
    created_at = None
    if target_farm:
        row = CropRecommendation(
            farm_id=target_farm.id,
            nitrogen=payload.nitrogen,
            phosphorus=payload.phosphorus,
            potassium=payload.potassium,
            temperature=payload.temperature,
            humidity=payload.humidity,
            soil_ph=payload.soil_ph,
            rainfall=payload.rainfall,
            recommended_crop=prediction["recommended_crop"],
            confidence_score=prediction["confidence_score"],
            alternatives_json=prediction["alternatives"],
            explanation=prediction["explanation"],
            model_version=prediction["model_version"],
            data_type="estimated",
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        rec_id = row.id
        created_at = row.created_at

    return CropRecommendResponse(
        id=rec_id,
        recommended_crop=prediction["recommended_crop"],
        confidence_score=prediction["confidence_score"],
        alternatives=prediction["alternatives"],
        explanation=prediction["explanation"],
        model_version=prediction["model_version"],
        data_type="estimated",
        created_at=created_at,
    )


@router.get("/{farm_id}/history", response_model=List[CropRecommendResponse])
def crop_recommendation_history(
    limit: int = Query(default=20, ge=1, le=100),
    farm: Farm = Depends(get_owned_farm),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(CropRecommendation)
        .filter(CropRecommendation.farm_id == farm.id)
        .order_by(desc(CropRecommendation.created_at))
        .limit(limit)
        .all()
    )
    return [
        CropRecommendResponse(
            id=r.id,
            recommended_crop=r.recommended_crop,
            confidence_score=r.confidence_score,
            alternatives=r.alternatives_json,
            explanation=r.explanation,
            model_version=r.model_version,
            data_type=r.data_type,
            created_at=r.created_at,
        )
        for r in rows
    ]
