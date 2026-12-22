from fastapi import APIRouter, Query

from app.core.firebase_client import rtdb
from app.data.crop_catalog import TARGET_VEGETABLES, VEGETABLE_CATALOG
from app.ml.crop_recommender import load_crop_bundle
from app.schemas.models import CropSelectionRequest
from app.services.crop_agent_service import run_agentic_crop_selection


router = APIRouter(prefix="/api/crops", tags=["Agentic AI Crop Selection"])


@router.get("/catalog")
def crop_catalog():
    bundle = load_crop_bundle()
    return {
        "vegetables": TARGET_VEGETABLES,
        "catalog": VEGETABLE_CATALOG,
        "ml_model": {
            "model_version": bundle["model_version"],
            "accuracy": bundle["accuracy"],
            "f1_macro": bundle["f1_macro"],
            "dataset_samples": bundle["dataset_samples"],
        },
    }


@router.post("/recommend")
async def recommend_vegetable(payload: CropSelectionRequest):
    return await run_agentic_crop_selection(payload)


@router.get("/history")
def recommendation_history(farm_id: str = Query(default="farm-mandya-01")):
    raw = rtdb.get(f"crop_recommendations/{farm_id}") or {}
    if not isinstance(raw, dict):
        return {"recommendations": []}
    items = [v for v in raw.values() if isinstance(v, dict)]
    items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
    return {"recommendations": items[:15]}
