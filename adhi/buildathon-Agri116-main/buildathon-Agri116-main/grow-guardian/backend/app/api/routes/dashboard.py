from fastapi import APIRouter, Query

from app.core.firebase_client import rtdb
from app.data.crop_catalog import TARGET_VEGETABLES, VEGETABLE_CATALOG
from app.schemas.models import CropSelectionRequest, FarmSettingsUpdate
from app.services.alert_service import list_alerts
from app.services.crop_agent_service import run_agentic_crop_selection
from app.services.iot_service import (
    generate_simulated_sensor_reading,
    get_farm_profile,
    get_latest_sensor,
    get_sensor_connection_status,
    get_sensor_history,
)
from app.services.market_service import get_market_prices
from app.services.pump_service import get_pump_state, list_irrigation_history
from app.services.resource_service import get_resource_optimization_report


router = APIRouter(prefix="/api/dashboard", tags=["Dashboard & Settings"])


@router.get("/overview")
async def get_dashboard_overview(farm_id: str = Query(default="farm-mandya-01")):
    farm = get_farm_profile(farm_id)
    latest = get_latest_sensor(farm_id)
    if not latest and farm.simulation_enabled:
        latest = generate_simulated_sensor_reading(farm_id)

    sensor_hist = get_sensor_history(farm_id, limit=24)
    conn = get_sensor_connection_status(farm, latest)
    pump = get_pump_state(farm_id)
    irr_history = list_irrigation_history(farm_id, limit=12)
    alerts = list_alerts(farm_id, include_acknowledged=False)
    resources = get_resource_optimization_report(farm_id)
    market = await get_market_prices(state=farm.state, market=farm.preferred_market)

    # Fetch latest AI recommendation or compute one if none logged
    raw_recs = rtdb.get(f"crop_recommendations/{farm_id}") or {}
    latest_rec = None
    if isinstance(raw_recs, dict) and raw_recs:
        items = [v for v in raw_recs.values() if isinstance(v, dict)]
        items.sort(key=lambda r: r.get("created_at", ""), reverse=True)
        latest_rec = items[0] if items else None
    if not latest_rec:
        computed = await run_agentic_crop_selection(CropSelectionRequest(farm_id=farm_id))
        latest_rec = computed.model_dump()

    return {
        "farm": farm.model_dump(),
        "latest_sensor": latest.model_dump() if latest else None,
        "sensor_history": [s.model_dump() for s in sensor_hist],
        "connection_status": conn,
        "pump": pump.model_dump(),
        "irrigation_history": [e.model_dump() for e in irr_history],
        "market_summary": market,
        "latest_ai_recommendation": latest_rec,
        "active_alerts": [a.model_dump() for a in alerts[:6]],
        "resource_metrics": {
            "water_consumption_liters": resources["water_consumption_liters"],
            "water_saved_liters": resources["water_saved_vs_flood_liters"],
            "irrigation_frequency": resources["irrigation_frequency"],
            "pump_operating_minutes": resources["pump_operating_minutes"],
        },
        "firebase_connected": rtdb.last_firebase_ok,
    }


@router.get("/settings")
def get_farm_settings(farm_id: str = Query(default="farm-mandya-01")):
    farm = get_farm_profile(farm_id)
    pump = get_pump_state(farm_id)
    return {
        "farm": farm.model_dump(),
        "pump_max_runtime_minutes": pump.max_runtime_minutes,
        "available_crops": TARGET_VEGETABLES,
        "crop_catalog": VEGETABLE_CATALOG,
    }


@router.patch("/settings")
def update_farm_settings(
    payload: FarmSettingsUpdate,
    farm_id: str = Query(default="farm-mandya-01"),
):
    farm = get_farm_profile(farm_id)
    updates = payload.model_dump(exclude_unset=True)

    max_runtime = updates.pop("max_runtime_minutes", None)
    if max_runtime is not None:
        rtdb.patch(f"pump_controls/{farm_id}", {"max_runtime_minutes": max_runtime})

    # If crop changed without explicit moisture threshold override, adopt catalog defaults
    if "current_crop" in updates and updates["current_crop"] in VEGETABLE_CATALOG:
        spec = VEGETABLE_CATALOG[updates["current_crop"]]
        if "moisture_min_threshold" not in updates:
            updates["moisture_min_threshold"] = spec["moisture_min"]
        if "moisture_target" not in updates:
            updates["moisture_target"] = spec["moisture_target"]

    if updates:
        rtdb.patch(f"farms/{farm_id}", updates)
    if "simulation_enabled" in updates:
        rtdb.patch(
            f"pump_controls/{farm_id}",
            {
                "is_simulated": bool(updates["simulation_enabled"]),
                "hardware_connected": not bool(updates["simulation_enabled"]),
            },
        )

    return {
        "farm": get_farm_profile(farm_id).model_dump(),
        "pump": get_pump_state(farm_id).model_dump(),
    }
