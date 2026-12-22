import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    agent,
    alerts,
    auth,
    crops,
    farms,
    fertilizer,
    irrigation,
    reports,
    sensors,
    weather,
)
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.ml.crop_predictor import load_crop_bundle
from app.models.entities import Farm
from app.services.agent_service import evaluate_farm_with_agent
from app.services.iot_service import generate_simulated_reading
from app.services.seed_service import seed_initial_data_if_empty


logger = logging.getLogger("agentic_agri")


async def _background_iot_and_agent_loop():
    """Periodically simulates IoT readings for simulation-enabled farms and runs continuous agent evaluation."""
    cycle = 0
    while True:
        try:
            await asyncio.sleep(max(5, settings.SIMULATOR_INTERVAL_SECONDS))
            cycle += 1
            with SessionLocal() as db:
                sim_farms = db.query(Farm).filter(Farm.simulation_enabled == True).all()  # noqa: E712
                for farm in sim_farms:
                    generate_simulated_reading(db, farm)
                    if cycle % 4 == 0:
                        await evaluate_farm_with_agent(db, farm, trigger_mode="scheduled")
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Background simulator/agent loop error: %s", exc)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    load_crop_bundle()
    with SessionLocal() as db:
        seed_initial_data_if_empty(db)

    bg_task = None
    if settings.ENABLE_IOT_SIMULATOR:
        bg_task = asyncio.create_task(_background_iot_and_agent_loop())

    try:
        yield
    finally:
        if bg_task:
            bg_task.cancel()
            try:
                await bg_task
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


app.include_router(auth.router)
app.include_router(farms.router)
app.include_router(sensors.router)
app.include_router(crops.router)
app.include_router(irrigation.router)
app.include_router(fertilizer.router)
app.include_router(weather.router)
app.include_router(alerts.router)
app.include_router(agent.router)
app.include_router(reports.router)
