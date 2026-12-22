import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import alerts, assistant, crops, dashboard, market, pump, resources, sensors
from app.core.config import settings
from app.ml.crop_recommender import load_crop_bundle
from app.services.alert_service import evaluate_sensor_and_system_alerts
from app.services.iot_service import generate_simulated_sensor_reading, get_farm_profile
from app.services.pump_service import evaluate_automatic_pump_logic
from app.services.seed_service import seed_firebase_if_empty


logger = logging.getLogger("grow_guardian")


async def _background_iot_and_pump_supervisor():
    while True:
        try:
            await asyncio.sleep(max(5, settings.SIMULATOR_INTERVAL_SECONDS))
            farm = get_farm_profile("farm-mandya-01")
            if farm.simulation_enabled:
                reading = generate_simulated_sensor_reading(farm.farm_id)
                pump_state = evaluate_automatic_pump_logic(farm, reading)
                evaluate_sensor_and_system_alerts(farm, reading, pump_state)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Background simulator loop warning: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    load_crop_bundle()
    seed_firebase_if_empty()

    task = None
    if settings.ENABLE_IOT_SIMULATOR:
        task = asyncio.create_task(_background_iot_and_pump_supervisor())
    try:
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.APP_VERSION}


app.include_router(dashboard.router)
app.include_router(sensors.router)
app.include_router(pump.router)
app.include_router(market.router)
app.include_router(crops.router)
app.include_router(assistant.router)
app.include_router(resources.router)
app.include_router(alerts.router)
