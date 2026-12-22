"""FastAPI backend orchestrator for Grow Guardian — IoT Crop Planning & Market Intelligence."""

from __future__ import annotations

import json
import os
import sys
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR.parent) not in sys.path:
    sys.path.insert(0, str(BASE_DIR.parent))

load_dotenv(BASE_DIR / ".env")
load_dotenv(BASE_DIR.parent / ".env")

from backend.agent_engine import run_agent_pipeline
from backend.agent_service import run_grow_guardian_agent
from backend.chatbot_dataset import get_dataset_summary
from backend.crop_planning_service import (
    add_rotation_history,
    delete_rotation_history,
    get_regional_distribution_and_saturation,
    list_rotation_history,
    register_or_update_regional_crop,
)
from backend.crop_recommendation import recommend_vegetables
from backend.irrigation_service import (
    apply_manual_or_mode_command,
    complete_active_cycle,
    compute_sdg_metrics,
    get_irrigation_status_and_history,
    record_decision_event,
    resolve_crop_moisture_band,
    sync_and_get_pump_state,
)
from backend.lifecycle_service import (
    GROWTH_STAGES,
    add_crop_activity,
    create_crop_lifecycle,
    delete_crop_lifecycle,
    get_water_and_resource_optimization,
    list_crop_lifecycles,
    update_crop_lifecycle_stage,
)
from backend.mandi_service import (
    fetch_mandi_commodities,
    fetch_mandi_history,
    fetch_mandi_prices,
    get_cached_snapshots_for_commodity,
)
from backend.price_analysis import analyze_vegetable_prices, get_vegetable_cards_snapshot
from backend.report_exporter import export_report_bytes
from backend.sensor_service import (
    get_recent_history,
    get_sensors_latest_payload,
    row_to_reading_dict,
    store_sensor_reading,
)
from backend.storage import (
    get_db_connection,
    get_db_path,
    get_farm_settings,
    get_firebase_config,
    init_db,
    record_alert,
    sync_firebase_node,
)
from backend.weather_service import (
    ScenarioType,
    clear_weather_cache,
    generate_weather_alerts,
    get_weather_forecast,
    search_locations,
    set_mock_scenario,
)

SIMPLE_UI_DIR = BASE_DIR.parent / "simple-ui"
FRONTEND_ROOT = BASE_DIR.parent / "frontend"
FRONTEND_DIST_DIR = FRONTEND_ROOT / "dist"
FRONTEND_DIR = (
    FRONTEND_DIST_DIR
    if FRONTEND_DIST_DIR.exists()
    else (SIMPLE_UI_DIR if SIMPLE_UI_DIR.exists() else FRONTEND_ROOT)
)

_sim_lock = threading.Lock()
_pending_simulator_sync: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Pydantic Request & Response Contracts
# ---------------------------------------------------------------------------


class SensorPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    device_id: str = Field(..., min_length=1, max_length=64, examples=["ESP32_MANDYA_01"])
    soil_moisture: float = Field(..., ge=0.0, le=100.0)
    temperature: float = Field(..., ge=-20.0, le=70.0)
    humidity: float = Field(..., ge=0.0, le=100.0)
    soil_ph: float = Field(..., ge=0.0, le=14.0)
    water_availability_pct: float = Field(default=78.0, ge=0.0, le=100.0)
    pump_active: bool = Field(...)
    is_simulated: bool = Field(default=True)


class SensorIngestionResponse(BaseModel):
    status: str
    pump_command: bool
    duration_sec: int
    ai_summary: str


class PumpOverrideRequest(BaseModel):
    mode: Literal["auto", "manual", "human_approval"] | None = None
    agent_mode: Literal["auto", "human_approval"] | None = None
    action: Literal[
        "toggle",
        "approve",
        "complete",
        "set_agent_mode",
        "pump_on",
        "pump_off",
        "emergency_stop",
        "clear_emergency_stop",
    ] | None = None
    pump_on: bool = False
    duration_sec: int = Field(default=300, ge=0, le=3600)


class IrrigationModeRequest(BaseModel):
    mode: Literal["auto", "manual", "human_approval"] = "auto"
    selected_crop: str | None = None
    moisture_trigger_pct: float | None = Field(default=None, ge=10.0, le=85.0)
    moisture_target_pct: float | None = Field(default=None, ge=20.0, le=95.0)
    max_runtime_safety_sec: int | None = Field(default=None, ge=60, le=1800)
    hardware_authorized: bool | None = None


class ManualPumpRequest(BaseModel):
    action: Literal["pump_on", "pump_off", "emergency_stop", "clear_emergency_stop"]
    duration_sec: int = Field(default=300, ge=0, le=1800)


class CropRecommendRequest(BaseModel):
    soil_moisture: float | None = Field(default=None, ge=0.0, le=100.0)
    temperature: float | None = Field(default=None, ge=-10.0, le=60.0)
    humidity: float | None = Field(default=None, ge=0.0, le=100.0)
    soil_ph: float | None = Field(default=None, ge=0.0, le=14.0)
    water_availability_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    state: str = Field(default="Karnataka")
    district: str | None = None
    market: str | None = None
    soil_type: str | None = None
    area_acres: float = Field(default=1.0, ge=0.1, le=500.0)
    nitrogen_n: float | None = Field(default=None, ge=0.0, le=500.0)
    phosphorus_p: float | None = Field(default=None, ge=0.0, le=500.0)
    potassium_k: float | None = Field(default=None, ge=0.0, le=500.0)
    farmer_id: str | None = None
    plot_id: str | None = None
    include_trends: bool = False


class RegionalDistributionRegisterRequest(BaseModel):
    state: str = Field(default="Karnataka", max_length=80)
    district: str = Field(default="Mandya", max_length=80)
    crop_name: str = Field(..., min_length=1, max_length=80)
    registered_farmers: int = Field(..., ge=0, le=100000)


class CropRotationCreateRequest(BaseModel):
    farmer_id: str | None = Field(default=None, max_length=80)
    plot_id: str | None = Field(default=None, max_length=80)
    crop_name: str = Field(..., min_length=1, max_length=80)
    season: Literal["Kharif", "Rabi", "Zaid"] = "Kharif"
    year: int = Field(default=2026, ge=2000, le=2050)
    start_date: str = Field(..., min_length=4, max_length=32)
    end_date: str = Field(..., min_length=4, max_length=32)
    yield_notes: str = Field(default="", max_length=400)


class CropLifecycleCreateRequest(BaseModel):
    crop_name: str = Field(..., min_length=1, max_length=80)
    variety: str = Field(default="Standard", max_length=80)
    area_acres: float = Field(default=1.0, ge=0.1, le=500.0)
    soil_type: str = Field(default="Loamy Soil", max_length=60)
    planting_date: str = Field(..., min_length=4, max_length=32)
    expected_harvest_date: str = Field(default="", max_length=32)
    current_stage_index: int = Field(default=0, ge=0, le=6)
    notes: str = Field(default="", max_length=500)


class CropLifecycleUpdateRequest(BaseModel):
    current_stage_index: int | None = Field(default=None, ge=0, le=6)
    status: str | None = Field(default=None, max_length=32)
    notes: str | None = Field(default=None, max_length=500)


class CropActivityCreateRequest(BaseModel):
    activity_type: Literal["irrigation", "fertilizer", "inspection", "harvest"] = "irrigation"
    title: str = Field(..., min_length=1, max_length=120)
    details: str = Field(default="", max_length=400)
    quantity: float = Field(default=0.0, ge=0.0, le=100000.0)
    unit: str = Field(default="", max_length=32)


class WeatherScenarioRequest(BaseModel):
    scenario: ScenarioType


class WeatherLocationUpdateRequest(BaseModel):
    location: str = Field(..., min_length=2, max_length=160)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    district: str | None = Field(default=None, max_length=80)
    state: str | None = Field(default=None, max_length=80)


FieldScenarioPreset = Literal[
    "normal_optimal",
    "dry_drought",
    "rain_incoming",
    "heatwave_stress",
]


class FieldScenarioRequest(BaseModel):
    scenario: FieldScenarioPreset
    device_id: str = Field(default="ESP32_MANDYA_01", min_length=1, max_length=64)


class ChatMessageItem(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2500)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    language: Literal["en", "kn", "hi", "ta", "te", "ml"] = "en"
    history: list[ChatMessageItem] = Field(default_factory=list)
    device_id: str | None = Field(default=None, max_length=64)


class SettingsUpdateRequest(BaseModel):
    farm_name: str | None = None
    farmer_name: str | None = None
    location: str | None = None
    state: str | None = None
    district: str | None = None
    market: str | None = None
    selected_crop: str | None = None
    moisture_trigger_pct: float | None = Field(default=None, ge=10.0, le=85.0)
    moisture_target_pct: float | None = Field(default=None, ge=20.0, le=95.0)
    max_runtime_safety_sec: int | None = Field(default=None, ge=60, le=1800)
    hardware_authorized: bool | None = None
    water_availability_pct: float | None = Field(default=None, ge=0.0, le=100.0)
    tank_capacity_liters: int | None = Field(default=None, ge=100, le=100000)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    simulation_mode: bool | None = None
    sensor_interval_sec: int | None = Field(default=None, ge=2, le=300)
    firebase_db_url: str | None = None
    ollama_base_url: str | None = None
    ollama_model: str | None = None


def _row_to_insight_dict(row: Any) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "reading_id": row["reading_id"],
        "device_id": str(row["device_id"]),
        "engine_mode": str(row["engine_mode"]),
        "fallback_reason": row["fallback_reason"],
        "step1_field_assessment": json.loads(row["step1_field_assessment"]),
        "step2_crop_plan": json.loads(row["step2_crop_plan"]),
        "step3_irrigation_action": json.loads(row["step3_irrigation_action"]),
        "reasoning_trace": json.loads(row["reasoning_trace"]),
        "weather_snapshot": json.loads(row["weather_snapshot"]),
        "critical_alerts": json.loads(row["critical_alerts"]),
        "ai_summary": str(row["ai_summary"]),
        "pump_command": bool(row["pump_command"]),
        "duration_sec": int(row["duration_sec"]),
        "created_at": str(row["created_at"]),
    }


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize SQLite schema on application startup."""
    init_db()
    yield


app = FastAPI(
    title="Grow Guardian — Intelligent Crop Planning & Resource Optimization API",
    version="3.0.0",
    description="Modular FastAPI backend for ESP32 IoT, Smart Irrigation, Karnataka Mandi Intelligence, ML Crop Recommendation, and Ollama Agentic AI.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


# ---------------------------------------------------------------------------
# Health & Settings Endpoints
# ---------------------------------------------------------------------------


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "Grow Guardian Backend",
        "firebase": get_firebase_config(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/settings")
def get_settings_endpoint() -> dict[str, Any]:
    farm = get_farm_settings()
    return {
        "status": "ok",
        "farm": farm,
        "firebase": get_firebase_config(),
        "ollama": {
            "base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            "model": os.getenv("OLLAMA_MODEL", "llama3.2"),
        },
        "mandi_api_base": os.getenv("MANDI_API_BASE_URL", "https://api.dharun.dev"),
    }


@app.post("/api/settings")
def update_settings_endpoint(payload: SettingsUpdateRequest) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        cur = get_farm_settings(conn)
        new_crop = payload.selected_crop.strip() if payload.selected_crop else cur["selected_crop"]
        trig, targ = resolve_crop_moisture_band(
            new_crop,
            payload.moisture_trigger_pct if payload.moisture_trigger_pct is not None else cur["moisture_trigger_pct"],
            payload.moisture_target_pct if payload.moisture_target_pct is not None else cur["moisture_target_pct"],
        )
        if payload.moisture_trigger_pct is not None:
            trig = payload.moisture_trigger_pct
        if payload.moisture_target_pct is not None:
            targ = max(trig + 5.0, payload.moisture_target_pct)

        conn.execute(
            """
            UPDATE farms
            SET farm_name = ?,
                farmer_name = ?,
                location = ?,
                state = ?,
                district = ?,
                market = ?,
                selected_crop = ?,
                moisture_trigger_pct = ?,
                moisture_target_pct = ?,
                max_runtime_safety_sec = ?,
                hardware_authorized = ?,
                water_availability_pct = ?,
                tank_capacity_liters = ?,
                latitude = ?,
                longitude = ?,
                simulation_mode = ?,
                sensor_interval_sec = ?,
                updated_at = ?
            WHERE id = 1
            """,
            (
                payload.farm_name if payload.farm_name is not None else cur["farm_name"],
                payload.farmer_name if payload.farmer_name is not None else cur["farmer_name"],
                payload.location if payload.location is not None else cur["location"],
                payload.state if payload.state is not None else cur["state"],
                payload.district if payload.district is not None else cur["district"],
                payload.market if payload.market is not None else cur["market"],
                new_crop,
                trig,
                targ,
                int(payload.max_runtime_safety_sec or cur["max_runtime_safety_sec"]),
                int(payload.hardware_authorized if payload.hardware_authorized is not None else cur["hardware_authorized"]),
                float(payload.water_availability_pct if payload.water_availability_pct is not None else cur["water_availability_pct"]),
                int(payload.tank_capacity_liters or cur["tank_capacity_liters"]),
                float(payload.latitude if payload.latitude is not None else cur.get("latitude", 12.52)),
                float(payload.longitude if payload.longitude is not None else cur.get("longitude", 76.90)),
                int(payload.simulation_mode if payload.simulation_mode is not None else cur.get("simulation_mode", 0)),
                int(payload.sensor_interval_sec or cur.get("sensor_interval_sec", 5)),
                now_iso,
            ),
        )
        updated_farm = get_farm_settings(conn)

    clear_weather_cache()

    if payload.firebase_db_url is not None:
        os.environ["FIREBASE_DB_URL"] = payload.firebase_db_url.strip()
    if payload.ollama_base_url is not None:
        os.environ["OLLAMA_BASE_URL"] = payload.ollama_base_url.strip()
    if payload.ollama_model is not None:
        os.environ["OLLAMA_MODEL"] = payload.ollama_model.strip()

    sync_firebase_node("grow_guardian/farm_settings", updated_farm)
    return {
        "status": "ok",
        "farm": updated_farm,
        "firebase": get_firebase_config(),
        "ollama": {
            "base_url": os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
            "model": os.getenv("OLLAMA_MODEL", "llama3.2"),
        },
    }


# ---------------------------------------------------------------------------
# IoT Sensor Ingestion & Telemetry Endpoints
# ---------------------------------------------------------------------------


def _process_sensor_ingestion(payload: SensorPayload) -> SensorIngestionResponse:
    """Shared ingestion pipeline supporting physical ESP32 hardware & simulation safely."""
    now_iso = datetime.now(timezone.utc).isoformat()
    sensor_dict = payload.model_dump()

    with get_db_connection() as conn:
        farm = get_farm_settings(conn)
        recent_history = get_recent_history(conn, device_id=payload.device_id, limit=10)
        pump_state = sync_and_get_pump_state(conn, device_id=payload.device_id)

    moisture_trigger, moisture_target = resolve_crop_moisture_band(
        farm["selected_crop"],
        farm["moisture_trigger_pct"],
        farm["moisture_target_pct"],
    )
    max_safety = int(farm["max_runtime_safety_sec"])
    weather_data = get_weather_forecast()

    ai_result = run_agent_pipeline(
        sensor_data=sensor_dict,
        recent_history=recent_history,
        weather_data=weather_data,
        moisture_trigger=moisture_trigger,
        moisture_target=moisture_target,
        max_runtime_safety_sec=max_safety,
    )

    ai_action = ai_result["step3_irrigation_action"]
    ai_advised_cmd = bool(ai_action["pump_command"])
    ai_advised_dur = min(max_safety, int(ai_action["duration_sec"])) if ai_advised_cmd else 0
    final_pump_cmd = ai_advised_cmd
    final_duration_sec = ai_advised_dur
    final_summary = str(ai_result["ai_summary"])
    rain_prob = float(ai_result["step1_field_assessment"].get("rain_probability_24h", 0.0))
    rain_soon = bool(ai_result["step1_field_assessment"].get("rain_expected_soon", False))

    event_type = "optimal_hold"
    event_title = "Optimal Standby"
    event_reason = f"Moisture {payload.soil_moisture:.0f}% optimal — Pump standby"
    completed_this_tick = False

    with get_db_connection() as conn:
        last_ev_row = conn.execute(
            "SELECT event_type, title FROM decision_events WHERE device_id = ? ORDER BY id DESC LIMIT 1",
            (payload.device_id,),
        ).fetchone()
        last_event_type = str(last_ev_row["event_type"]) if last_ev_row else None
        last_event_title = str(last_ev_row["title"]) if last_ev_row else None

        # Safety Rule 1: Emergency STOP overrides everything
        if pump_state.get("emergency_stop"):
            final_pump_cmd = False
            final_duration_sec = 0
            ai_action["pump_command"] = False
            ai_action["duration_sec"] = 0
            final_summary = f"[EMERGENCY STOP LOCKED] {final_summary}"
            event_type = "manual_override"
            event_title = "EMERGENCY STOP"
            event_reason = "Pump locked OFF due to Emergency STOP interlock."

        # Safety Rule 2: Manual commands must NOT be overridden by automatic AI decisions
        elif pump_state["control_mode"] == "manual":
            manual_on = bool(pump_state["manual_pump_on"])
            final_pump_cmd = manual_on
            final_duration_sec = (
                min(max_safety, int(pump_state["remaining_sec"] or pump_state["manual_duration_sec"]))
                if manual_on
                else 0
            )
            override_tag = "PUMP ON" if manual_on else "PUMP OFF"
            ai_action["pump_command"] = final_pump_cmd
            ai_action["duration_sec"] = final_duration_sec
            ai_action["decision_reason"] = (
                f"Manual Override active ({override_tag}). Automatic AI advisory ({'ON' if ai_advised_cmd else 'OFF'}) "
                "does not override farmer manual control."
            )
            final_summary = f"[MANUAL OVERRIDE: {override_tag}] {final_summary}"
            event_type = "manual_override"
            event_title = f"Manual {'ON' if manual_on else 'OFF'}"
            event_reason = f"Manual pump {'ON for ' + str(final_duration_sec) + 's' if manual_on else 'turned OFF'}"

            if manual_on and rain_soon:
                ai_result["critical_alerts"].insert(
                    0,
                    {
                        "severity": "warning",
                        "title": "Manual Pump ON Ahead of Rain",
                        "message": f"Pump forced ON manually while 24h rain risk is {rain_prob:.0f}%.",
                    },
                )

        # Safety Rule 3: Physical hardware requires explicit authorization if human_approval or un-armed physical ESP32
        elif (not payload.is_simulated and not farm["hardware_authorized"]) or pump_state["agent_mode"] == "human_approval":
            if pump_state["active_pump_on"] and pump_state["remaining_sec"] > 0 and (
                payload.is_simulated or farm["hardware_authorized"]
            ):
                final_pump_cmd = True
                final_duration_sec = int(pump_state["remaining_sec"])
                event_type = "human_approved"
                event_title = "Approved"
                event_reason = f"Farmer approved — Pump ON for {final_duration_sec}s"
            elif ai_advised_cmd:
                final_pump_cmd = False
                final_duration_sec = 0
                ai_action["pump_command"] = False
                ai_action["duration_sec"] = 0
                pending_tag = "HARDWARE AUTHORIZATION REQUIRED" if not payload.is_simulated and not farm["hardware_authorized"] else "PENDING FARMER APPROVAL"
                final_summary = f"[{pending_tag}] {final_summary}"
                conn.execute(
                    """
                    UPDATE pump_control_state
                    SET control_mode = 'human_approval',
                        pending_approval = 1,
                        pending_duration_sec = ?,
                        pending_reason = ?,
                        updated_at = ?
                    WHERE id = 1
                    """,
                    (ai_advised_dur, str(ai_action["decision_reason"]), now_iso),
                )
                event_type = "pending_approval"
                event_title = "Pending Approval"
                event_reason = f"Moisture {payload.soil_moisture:.0f}% — Waiting for farmer authorization"
            else:
                conn.execute(
                    """
                    UPDATE pump_control_state
                    SET pending_approval = 0, pending_duration_sec = 0, pending_reason = NULL, updated_at = ?
                    WHERE id = 1
                    """,
                    (now_iso,),
                )
                if rain_soon and payload.soil_moisture < moisture_trigger:
                    event_type = "rain_delay"
                    event_title = "Rain Delay"
                    event_reason = f"Rain {rain_prob:.0f}% expected — Irrigation skipped"
                else:
                    event_type = "optimal_hold"
                    event_title = "Optimal Standby"
                    event_reason = f"Moisture {payload.soil_moisture:.0f}% optimal — Pump standby"
        else:
            # Auto AI Mode
            if ai_advised_cmd:
                if not pump_state["active_pump_on"]:
                    conn.execute(
                        """
                        UPDATE pump_control_state
                        SET control_mode = 'auto',
                            active_pump_on = 1,
                            active_duration_sec = ?,
                            pump_started_at = ?,
                            trigger_source = 'auto_ai',
                            pending_approval = 0,
                            pending_duration_sec = 0,
                            pending_reason = NULL,
                            updated_at = ?
                        WHERE id = 1
                        """,
                        (ai_advised_dur, now_iso, now_iso),
                    )
                    final_duration_sec = ai_advised_dur
                else:
                    final_duration_sec = int(pump_state["remaining_sec"] or ai_advised_dur)
                event_type = "pump_triggered"
                event_title = "Pump ON"
                event_reason = f"Moisture {payload.soil_moisture:.0f}% (<{moisture_trigger:.0f}%) — Pump ON for {final_duration_sec}s"
            else:
                if pump_state["active_pump_on"]:
                    row_now = conn.execute("SELECT * FROM pump_control_state WHERE id = 1").fetchone()
                    if row_now is not None:
                        complete_active_cycle(conn, row_now, device_id=payload.device_id, status="completed")
                        completed_this_tick = True
                if rain_soon and payload.soil_moisture < moisture_trigger:
                    event_type = "rain_delay"
                    event_title = "Rain Delay"
                    event_reason = f"Rain {rain_prob:.0f}% expected — Irrigation skipped"
                else:
                    event_type = "optimal_hold"
                    event_title = "Optimal Standby"
                    event_reason = f"Moisture {payload.soil_moisture:.0f}% optimal — Pump standby"

        reading_id = store_sensor_reading(
            conn,
            device_id=payload.device_id,
            soil_moisture=payload.soil_moisture,
            temperature=payload.temperature,
            humidity=payload.humidity,
            soil_ph=payload.soil_ph,
            water_availability_pct=payload.water_availability_pct,
            is_simulated=payload.is_simulated,
            pump_active=payload.pump_active,
            pump_command=final_pump_cmd,
            duration_sec=final_duration_sec,
            ai_summary=final_summary,
            created_at=now_iso,
        )

        conn.execute(
            """
            INSERT INTO ai_insights (
                reading_id, device_id, engine_mode, fallback_reason,
                step1_field_assessment, step2_crop_plan, step3_irrigation_action,
                reasoning_trace, weather_snapshot, critical_alerts,
                ai_summary, pump_command, duration_sec, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                reading_id,
                payload.device_id,
                ai_result["engine_mode"],
                ai_result.get("fallback_reason"),
                json.dumps(ai_result["step1_field_assessment"]),
                json.dumps(ai_result["step2_crop_plan"]),
                json.dumps(ai_action),
                json.dumps(ai_result["reasoning_trace"]),
                json.dumps(ai_result["weather_snapshot"]),
                json.dumps(ai_result["critical_alerts"]),
                final_summary,
                int(final_pump_cmd),
                final_duration_sec,
                now_iso,
            ),
        )

        for al in ai_result["critical_alerts"]:
            if al.get("severity") in ("critical", "warning"):
                record_alert(
                    conn,
                    device_id=payload.device_id,
                    severity=str(al["severity"]),
                    category="agronomy",
                    title=str(al["title"]),
                    message=str(al["message"]),
                    created_at=now_iso,
                )

        should_log_event = False
        if not completed_this_tick:
            if event_type == "manual_override":
                should_log_event = (
                    last_event_type != "manual_override" or last_event_title != event_title
                )
            elif event_type == "human_approved":
                should_log_event = False
            else:
                should_log_event = event_type != last_event_type

        if should_log_event:
            record_decision_event(
                conn,
                device_id=payload.device_id,
                event_type=event_type,
                title=event_title,
                reason=event_reason,
                soil_moisture=payload.soil_moisture,
                temperature=payload.temperature,
                rain_prob=rain_prob,
                duration_sec=final_duration_sec,
                created_at=now_iso,
            )

    return SensorIngestionResponse(
        status="ok",
        pump_command=final_pump_cmd,
        duration_sec=final_duration_sec,
        ai_summary=final_summary,
    )


@app.post("/api/sensor-data", response_model=SensorIngestionResponse)
@app.post("/api/sensors/ingest", response_model=SensorIngestionResponse)
def ingest_sensor_data(payload: SensorPayload) -> SensorIngestionResponse:
    return _process_sensor_ingestion(payload)


def _build_latest_response(device_id: str | None = None) -> dict[str, Any]:
    sensor_bundle = get_sensors_latest_payload(device_id=device_id)
    with get_db_connection() as conn:
        pump_state = sync_and_get_pump_state(conn, device_id=device_id or "ESP32_MANDYA_01")
        sdg_metrics = compute_sdg_metrics(conn)
        farm = get_farm_settings(conn)
        if sensor_bundle.get("has_data") and sensor_bundle.get("connectivity") == "offline":
            existing_conn = conn.execute(
                "SELECT id FROM alerts WHERE category = 'connectivity' AND acknowledged = 0 LIMIT 1"
            ).fetchone()
            if existing_conn is None:
                dev = (sensor_bundle.get("latest") or {}).get("device_id", device_id or "ESP32_MANDYA_01")
                record_alert(
                    conn,
                    device_id=str(dev),
                    severity="warning",
                    category="connectivity",
                    title="ESP32 Telemetry Offline",
                    message=f"No telemetry heartbeat received recently from {dev}. Check Wi-Fi/power or enable Simulation Mode.",
                )

    latest_dict = sensor_bundle["latest"]
    if latest_dict is not None:
        if pump_state.get("emergency_stop"):
            latest_dict["effective_pump_command"] = False
            latest_dict["effective_duration_sec"] = 0
        elif pump_state["control_mode"] == "manual":
            latest_dict["effective_pump_command"] = pump_state["manual_pump_on"]
            latest_dict["effective_duration_sec"] = (
                pump_state["remaining_sec"] or pump_state["manual_duration_sec"]
                if pump_state["manual_pump_on"]
                else 0
            )
        elif pump_state["active_pump_on"]:
            latest_dict["effective_pump_command"] = True
            latest_dict["effective_duration_sec"] = pump_state["remaining_sec"] or pump_state["active_duration_sec"]
        elif pump_state["agent_mode"] == "human_approval" and pump_state["pending_approval"]:
            latest_dict["effective_pump_command"] = False
            latest_dict["effective_duration_sec"] = 0
        else:
            latest_dict["effective_pump_command"] = latest_dict["pump_command"]
            latest_dict["effective_duration_sec"] = latest_dict["duration_sec"]

    return {
        **sensor_bundle,
        "pump_control": pump_state,
        "sdg_metrics": sdg_metrics,
        "farm": farm,
        "firebase": get_firebase_config(),
    }


@app.get("/api/latest")
@app.get("/api/sensors/latest")
def get_latest_telemetry(device_id: str | None = Query(default=None)) -> dict[str, Any]:
    return _build_latest_response(device_id=device_id)


@app.get("/api/history")
@app.get("/api/sensors/history")
def get_telemetry_history(
    limit: int = Query(default=48, ge=1, le=500),
    device_id: str | None = Query(default=None),
    range_window: str | None = Query(default=None, alias="range", pattern="^(24h|7d|30d)$"),
) -> dict[str, Any]:
    with get_db_connection() as conn:
        readings = get_recent_history(conn, device_id=device_id, limit=limit, range_window=range_window)
    return {"count": len(readings), "device_id": device_id, "range": range_window, "readings": readings}


@app.get("/api/ai-insights")
def get_ai_insights(device_id: str | None = Query(default=None)) -> dict[str, Any]:
    with get_db_connection() as conn:
        pump_state = sync_and_get_pump_state(conn, device_id=device_id or "ESP32_MANDYA_01")
        sdg_metrics = compute_sdg_metrics(conn)
        if device_id:
            row = conn.execute(
                "SELECT * FROM ai_insights WHERE device_id = ? ORDER BY id DESC LIMIT 1",
                (device_id,),
            ).fetchone()
        else:
            row = conn.execute("SELECT * FROM ai_insights ORDER BY id DESC LIMIT 1").fetchone()

    live_weather = get_weather_forecast()
    if row is None:
        return {
            "has_data": False,
            "insight": None,
            "weather": live_weather,
            "pump_control": pump_state,
            "sdg_metrics": sdg_metrics,
        }
    return {
        "has_data": True,
        "insight": _row_to_insight_dict(row),
        "weather": live_weather,
        "pump_control": pump_state,
        "sdg_metrics": sdg_metrics,
    }


# ---------------------------------------------------------------------------
# Smart Water Pump Control Endpoints
# ---------------------------------------------------------------------------


@app.post("/api/pump-override")
def set_pump_override(payload: PumpOverrideRequest) -> dict[str, Any]:
    return apply_manual_or_mode_command(
        mode=payload.mode,
        agent_mode=payload.agent_mode,
        action=payload.action,
        pump_on=payload.pump_on,
        duration_sec=payload.duration_sec,
    )


@app.post("/api/irrigation/manual")
def manual_irrigation_endpoint(payload: ManualPumpRequest) -> dict[str, Any]:
    return apply_manual_or_mode_command(
        mode="manual",
        action=payload.action,
        pump_on=payload.action == "pump_on",
        duration_sec=payload.duration_sec,
    )


@app.post("/api/irrigation/mode")
def irrigation_mode_endpoint(payload: IrrigationModeRequest) -> dict[str, Any]:
    return apply_manual_or_mode_command(
        mode=payload.mode,
        selected_crop=payload.selected_crop,
        moisture_trigger_pct=payload.moisture_trigger_pct,
        moisture_target_pct=payload.moisture_target_pct,
        max_runtime_safety_sec=payload.max_runtime_safety_sec,
        hardware_authorized=payload.hardware_authorized,
    )


@app.get("/api/irrigation/status")
def irrigation_status_endpoint(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
    return get_irrigation_status_and_history(limit=limit)


# ---------------------------------------------------------------------------
# Live Karnataka Vegetable Market Intelligence Endpoints (api.dharun.dev)
# ---------------------------------------------------------------------------


@app.get("/api/mandi/commodities")
def get_mandi_commodities_endpoint(
    state: str = Query(default="Karnataka"),
    force_refresh: bool = Query(default=False),
) -> dict[str, Any]:
    return fetch_mandi_commodities(state=state, force_refresh=force_refresh)


@app.get("/api/mandi/prices")
def get_mandi_prices_endpoint(
    commodity: str | None = Query(default=None),
    state: str = Query(default="Karnataka"),
    district: str | None = Query(default=None),
    market: str | None = Query(default=None),
    date: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    force_refresh: bool = Query(default=False),
) -> dict[str, Any]:
    return fetch_mandi_prices(
        commodity=commodity,
        state=state,
        district=district,
        market=market,
        date=date,
        limit=limit,
        force_refresh=force_refresh,
    )


@app.get("/api/mandi/cards")
def get_mandi_cards_endpoint(
    state: str = Query(default="Karnataka"),
    district: str | None = Query(default=None),
    market: str | None = Query(default=None),
    date: str | None = Query(default=None),
) -> dict[str, Any]:
    return get_vegetable_cards_snapshot(
        state=state,
        district=district,
        market=market,
        target_date=date,
    )


@app.get("/api/mandi/history")
def get_mandi_history_endpoint(
    commodity: str = Query(default="Tomato"),
    state: str = Query(default="Karnataka"),
    district: str | None = Query(default=None),
    market: str | None = Query(default=None),
    days: int = Query(default=15, ge=2, le=30),
) -> dict[str, Any]:
    return fetch_mandi_history(
        commodity=commodity,
        state=state,
        district=district,
        market=market,
        days=days,
    )


@app.get("/api/mandi/analytics")
def get_mandi_analytics_endpoint(
    commodity: str = Query(default="Tomato"),
    state: str = Query(default="Karnataka"),
    district: str | None = Query(default=None),
    market: str | None = Query(default=None),
    days: int = Query(default=15, ge=2, le=30),
) -> dict[str, Any]:
    return analyze_vegetable_prices(
        commodity=commodity,
        state=state,
        district=district,
        market=market,
        days=days,
    )


@app.get("/api/mandi/snapshots")
def get_mandi_snapshots_endpoint(
    commodity: str = Query(default="Tomato"),
    state: str = Query(default="Karnataka"),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    snaps = get_cached_snapshots_for_commodity(commodity=commodity, state=state, limit=limit)
    return {"status": "ok", "count": len(snaps), "snapshots": snaps}


# ---------------------------------------------------------------------------
# AI Crop Advisor (ML Suitability + Live Mandi Economics) & Agentic Chat
# ---------------------------------------------------------------------------


@app.post("/api/crop/recommend")
@app.get("/api/crop/recommend")
def crop_recommend_endpoint(
    payload: CropRecommendRequest | None = None,
    state: str = Query(default="Karnataka"),
    district: str | None = Query(default=None),
    soil_type: str | None = Query(default=None),
    area_acres: float = Query(default=1.0, ge=0.1, le=500.0),
    include_trends: bool = Query(default=False),
) -> dict[str, Any]:
    sensors = get_sensors_latest_payload()
    latest = sensors.get("latest") or {}
    farm = get_farm_settings()
    weather = get_weather_forecast()
    fc24 = (weather.get("forecast_24h") or {}) if isinstance(weather, dict) else {}
    cur_wx = (weather.get("current") or {}) if isinstance(weather, dict) else {}

    req = payload or CropRecommendRequest(
        state=state,
        district=district,
        soil_type=soil_type,
        area_acres=area_acres,
        include_trends=include_trends,
    )
    return recommend_vegetables(
        soil_moisture=float(req.soil_moisture if req.soil_moisture is not None else latest.get("soil_moisture", 42.0)),
        temperature=float(req.temperature if req.temperature is not None else latest.get("temperature", 28.5)),
        humidity=float(req.humidity if req.humidity is not None else latest.get("humidity", 62.0)),
        soil_ph=float(req.soil_ph if req.soil_ph is not None else latest.get("soil_ph", 6.5)),
        water_availability_pct=float(
            req.water_availability_pct
            if req.water_availability_pct is not None
            else latest.get("water_availability_pct", farm["water_availability_pct"])
        ),
        rainfall_mm=float(fc24.get("expected_rain_mm", 0.0) or 0.0),
        rain_probability_pct=float(fc24.get("rain_probability_percent", 0.0) or 0.0),
        wind_speed_kmh=float(cur_wx.get("wind_speed_kmh", 10.0) or 10.0),
        forecast_max_temp_c=fc24.get("max_temp_c"),
        forecast_min_temp_c=fc24.get("min_temp_c"),
        weather_condition=cur_wx.get("condition"),
        state=req.state or farm["state"],
        district=req.district or farm["district"],
        market=req.market,
        soil_type=req.soil_type,
        area_acres=req.area_acres,
        nitrogen_n=req.nitrogen_n,
        phosphorus_p=req.phosphorus_p,
        potassium_k=req.potassium_k,
        farmer_id=req.farmer_id or farm.get("farmer_name"),
        plot_id=req.plot_id or farm.get("farm_name"),
        include_trends=req.include_trends,
    )


@app.post("/api/agent/chat")
@app.post("/api/chat")
def agent_chat_endpoint(payload: ChatRequest) -> dict[str, Any]:
    return run_grow_guardian_agent(
        message=payload.message,
        language=payload.language,
        history=[h.model_dump() for h in payload.history],
    )


@app.get("/api/chatbot-dataset/summary")
def get_chatbot_dataset_summary_endpoint() -> dict[str, Any]:
    return get_dataset_summary()


# ---------------------------------------------------------------------------
# Simulator Scenarios, Alerts, Decision Log, Reports & Weather
# ---------------------------------------------------------------------------


@app.post("/api/simulate-scenario")
def simulate_field_scenario(payload: FieldScenarioRequest) -> dict[str, Any]:
    """Inject preset simulated farm & weather conditions clearly tagged `is_simulated=True`."""
    global _pending_simulator_sync

    presets: dict[str, dict[str, Any]] = {
        "normal_optimal": {
            "weather": "normal_optimal",
            "soil_moisture": 55.0,
            "temperature": 28.5,
            "humidity": 62.0,
            "soil_ph": 6.6,
            "water_availability_pct": 82.0,
        },
        "dry_drought": {
            "weather": "dry_drought",
            "soil_moisture": 28.0,
            "temperature": 35.0,
            "humidity": 42.0,
            "soil_ph": 6.5,
            "water_availability_pct": 54.0,
        },
        "rain_incoming": {
            "weather": "rain_incoming",
            "soil_moisture": 35.0,
            "temperature": 26.0,
            "humidity": 85.0,
            "soil_ph": 6.6,
            "water_availability_pct": 88.0,
        },
        "heatwave_stress": {
            "weather": "heatwave_stress",
            "soil_moisture": 38.0,
            "temperature": 41.0,
            "humidity": 30.0,
            "soil_ph": 6.7,
            "water_availability_pct": 46.0,
        },
    }

    cfg = presets[payload.scenario]
    set_mock_scenario(cfg["weather"])

    with get_db_connection() as conn:
        st = conn.execute("SELECT active_pump_on FROM pump_control_state WHERE id = 1").fetchone()
        was_pump_active = bool(st and st["active_pump_on"])
        if payload.scenario in ("rain_incoming", "normal_optimal") and st and bool(st["active_pump_on"]):
            now_iso = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "UPDATE pump_control_state SET active_pump_on = 0, active_duration_sec = 0, pump_started_at = NULL, updated_at = ? WHERE id = 1",
                (now_iso,),
            )
            was_pump_active = False

    sensor_payload = SensorPayload(
        device_id=payload.device_id,
        soil_moisture=cfg["soil_moisture"],
        temperature=cfg["temperature"],
        humidity=cfg["humidity"],
        soil_ph=cfg["soil_ph"],
        water_availability_pct=cfg["water_availability_pct"],
        pump_active=was_pump_active,
        is_simulated=True,
    )
    res = _process_sensor_ingestion(sensor_payload)

    with _sim_lock:
        _pending_simulator_sync = {
            "soil_moisture": cfg["soil_moisture"],
            "temperature": cfg["temperature"],
            "humidity": cfg["humidity"],
            "soil_ph": cfg["soil_ph"],
            "water_availability_pct": cfg["water_availability_pct"],
            "pump_active": res.pump_command,
        }

    return {
        "status": "ok",
        "scenario": payload.scenario,
        "telemetry": sensor_payload.model_dump(),
        "pump_command": res.pump_command,
        "duration_sec": res.duration_sec,
        "ai_summary": res.ai_summary,
    }


@app.get("/api/simulator-sync")
def pop_simulator_sync() -> dict[str, Any]:
    global _pending_simulator_sync
    with _sim_lock:
        sync_data = _pending_simulator_sync
        _pending_simulator_sync = None
    return {"has_override": sync_data is not None, "state": sync_data}


@app.get("/api/sdg-metrics")
def get_sdg_metrics() -> dict[str, Any]:
    with get_db_connection() as conn:
        return compute_sdg_metrics(conn)


@app.get("/api/decision-log")
def get_decision_log(limit: int = Query(default=12, ge=1, le=50)) -> dict[str, Any]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM decision_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    events = [
        {
            "id": int(r["id"]),
            "device_id": str(r["device_id"]),
            "event_type": str(r["event_type"]),
            "title": str(r["title"]),
            "reason": str(r["reason"]),
            "soil_moisture": r["soil_moisture"],
            "temperature": r["temperature"],
            "rain_prob": r["rain_prob"],
            "duration_sec": int(r["duration_sec"] or 0),
            "water_liters": round(float(r["water_liters"] or 0.0), 1),
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]
    return {"count": len(events), "events": events}


@app.get("/api/alerts")
def get_alerts_endpoint(limit: int = Query(default=25, ge=1, le=100)) -> dict[str, Any]:
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM alerts ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        unread = int(conn.execute("SELECT COUNT(*) FROM alerts WHERE acknowledged = 0").fetchone()[0])
    alerts = [
        {
            "id": int(r["id"]),
            "device_id": str(r["device_id"]),
            "severity": str(r["severity"]),
            "category": str(r["category"]),
            "title": str(r["title"]),
            "message": str(r["message"]),
            "acknowledged": bool(r["acknowledged"]),
            "created_at": str(r["created_at"]),
        }
        for r in rows
    ]
    return {"status": "ok", "unread_count": unread, "count": len(alerts), "alerts": alerts}


@app.post("/api/alerts/{alert_id}/ack")
def acknowledge_alert_endpoint(alert_id: int) -> dict[str, Any]:
    with get_db_connection() as conn:
        conn.execute("UPDATE alerts SET acknowledged = 1 WHERE id = ?", (alert_id,))
    return {"status": "ok", "id": alert_id}


@app.get("/api/reports/summary")
def get_reports_summary_endpoint() -> dict[str, Any]:
    sensors = get_sensors_latest_payload()
    irr = get_irrigation_status_and_history(limit=25)
    with get_db_connection() as conn:
        sdg = compute_sdg_metrics(conn)
        farm = get_farm_settings(conn)
        history_rows = get_recent_history(conn, limit=30)
        snapshots_cnt = int(conn.execute("SELECT COUNT(*) FROM market_price_snapshots").fetchone()[0])
        alert_rows = conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]

    return {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "farm": farm,
        "latest_sensor": sensors.get("latest"),
        "sdg_metrics": sdg,
        "irrigation_summary": {
            "total_cycles": irr["total_cycles"],
            "total_water_liters": irr["total_water_liters"],
            "today_water_liters": irr["today_water_liters"],
            "recent_cycles": irr["history"][:10],
        },
        "market_snapshots_cached": snapshots_cnt,
        "alerts_logged": int(alert_rows or 0),
        "recent_readings": history_rows[-15:],
    }


@app.get("/api/reports/export")
def export_report_endpoint(
    report_type: Literal["sensor", "irrigation", "water", "market", "crop"] = Query(default="sensor"),
    fmt: Literal["csv", "pdf"] = Query(default="csv", alias="format"),
) -> Response:
    raw, mime, filename = export_report_bytes(report_type=report_type, fmt=fmt)
    return Response(
        content=raw,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/crops/lifecycle")
def get_crop_lifecycles_endpoint() -> dict[str, Any]:
    crops = list_crop_lifecycles()
    return {
        "status": "ok",
        "stages": list(GROWTH_STAGES),
        "count": len(crops),
        "crops": crops,
    }


@app.post("/api/crops/lifecycle")
def create_crop_lifecycle_endpoint(payload: CropLifecycleCreateRequest) -> dict[str, Any]:
    crop = create_crop_lifecycle(
        crop_name=payload.crop_name,
        variety=payload.variety,
        area_acres=payload.area_acres,
        soil_type=payload.soil_type,
        planting_date=payload.planting_date,
        expected_harvest_date=payload.expected_harvest_date,
        current_stage_index=payload.current_stage_index,
        notes=payload.notes,
    )
    return {"status": "ok", "crop": crop}


@app.patch("/api/crops/lifecycle/{lifecycle_id}")
def update_crop_lifecycle_endpoint(lifecycle_id: int, payload: CropLifecycleUpdateRequest) -> dict[str, Any]:
    crop = update_crop_lifecycle_stage(
        lifecycle_id,
        current_stage_index=payload.current_stage_index,
        status=payload.status,
        notes=payload.notes,
    )
    if crop is None:
        raise HTTPException(status_code=404, detail=f"Crop lifecycle {lifecycle_id} not found")
    return {"status": "ok", "crop": crop}


@app.post("/api/crops/lifecycle/{lifecycle_id}/activity")
def add_crop_activity_endpoint(lifecycle_id: int, payload: CropActivityCreateRequest) -> dict[str, Any]:
    crop = add_crop_activity(
        lifecycle_id,
        activity_type=payload.activity_type,
        title=payload.title,
        details=payload.details,
        quantity=payload.quantity,
        unit=payload.unit,
    )
    if crop is None:
        raise HTTPException(status_code=404, detail=f"Crop lifecycle {lifecycle_id} not found")
    return {"status": "ok", "crop": crop}


@app.delete("/api/crops/lifecycle/{lifecycle_id}")
def delete_crop_lifecycle_endpoint(lifecycle_id: int) -> dict[str, Any]:
    deleted = delete_crop_lifecycle(lifecycle_id)
    return {"status": "ok" if deleted else "not_found", "id": lifecycle_id}


@app.get("/api/crops/distribution")
def get_crop_distribution_endpoint(
    state: str = Query(default="Karnataka"),
    district: str | None = Query(default=None),
) -> dict[str, Any]:
    farm = get_farm_settings()
    return get_regional_distribution_and_saturation(
        state=state or farm["state"],
        district=district or farm["district"],
        persist_alerts=True,
    )


@app.post("/api/crops/distribution/register")
def register_crop_distribution_endpoint(payload: RegionalDistributionRegisterRequest) -> dict[str, Any]:
    return register_or_update_regional_crop(
        state=payload.state,
        district=payload.district,
        crop_name=payload.crop_name,
        registered_farmers=payload.registered_farmers,
    )


@app.get("/api/crops/rotation")
def get_crop_rotation_endpoint(
    farmer_id: str | None = Query(default=None),
    plot_id: str | None = Query(default=None),
) -> dict[str, Any]:
    return list_rotation_history(farmer_id=farmer_id, plot_id=plot_id)


@app.post("/api/crops/rotation")
def create_crop_rotation_endpoint(payload: CropRotationCreateRequest) -> dict[str, Any]:
    rec = add_rotation_history(
        farmer_id=payload.farmer_id,
        plot_id=payload.plot_id,
        crop_name=payload.crop_name,
        season=payload.season,
        year=payload.year,
        start_date=payload.start_date,
        end_date=payload.end_date,
        yield_notes=payload.yield_notes,
    )
    return {"status": "ok", "record": rec}


@app.delete("/api/crops/rotation/{record_id}")
def delete_crop_rotation_endpoint(record_id: int) -> dict[str, Any]:
    deleted = delete_rotation_history(record_id)
    return {"status": "ok" if deleted else "not_found", "id": record_id}


@app.get("/api/optimization/summary")
def get_optimization_summary_endpoint() -> dict[str, Any]:
    return get_water_and_resource_optimization()


def _attach_weather_alerts_and_persist(weather_data: dict[str, Any]) -> dict[str, Any]:
    """Enrich weather payload with agronomic/crop alerts and persist critical/warning alerts."""
    farm = get_farm_settings()
    latest = (get_sensors_latest_payload().get("latest") or {})
    soil_m = latest.get("soil_moisture")
    alerts = generate_weather_alerts(
        weather_data,
        selected_crop=farm.get("selected_crop", "Tomato"),
        soil_moisture=float(soil_m) if soil_m is not None else None,
        moisture_trigger=float(farm.get("moisture_trigger_pct", 42.0)),
    )
    if weather_data.get("available"):
        with get_db_connection() as conn:
            for al in alerts:
                if al["severity"] in ("critical", "warning"):
                    record_alert(
                        conn,
                        device_id=str(latest.get("device_id") or "ESP32_MANDYA_01"),
                        severity=al["severity"],
                        category=al.get("category", "weather"),
                        title=al["title"],
                        message=al["message"],
                    )
    return {**weather_data, "alerts": alerts}


@app.get("/api/weather")
@app.get("/api/weather/forecast")
def get_weather_endpoint(
    force_refresh: bool = Query(default=False),
    location: str | None = Query(default=None),
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
    live: bool = Query(default=False),
) -> dict[str, Any]:
    data = get_weather_forecast(
        force_refresh=force_refresh,
        location=location,
        latitude=latitude,
        longitude=longitude,
        prefer_live=live or bool(location),
    )
    return _attach_weather_alerts_and_persist(data)


@app.get("/api/weather/current")
def get_weather_current_endpoint(
    force_refresh: bool = Query(default=False),
    location: str | None = Query(default=None),
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
) -> dict[str, Any]:
    data = _attach_weather_alerts_and_persist(
        get_weather_forecast(
            force_refresh=force_refresh,
            location=location,
            latitude=latitude,
            longitude=longitude,
        )
    )
    return {
        "status": data.get("status", "ok"),
        "available": data.get("available", False),
        "error": data.get("error"),
        "location": data.get("location"),
        "latitude": data.get("latitude"),
        "longitude": data.get("longitude"),
        "source": data.get("source"),
        "provider": data.get("provider"),
        "attribution": data.get("attribution"),
        "attribution_url": data.get("attribution_url"),
        "is_forecast": False,
        "current": data.get("current"),
        "alerts": data.get("alerts", []),
        "fetched_at": data.get("fetched_at"),
    }


@app.get("/api/weather/hourly")
def get_weather_hourly_endpoint(
    force_refresh: bool = Query(default=False),
    location: str | None = Query(default=None),
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
) -> dict[str, Any]:
    data = get_weather_forecast(
        force_refresh=force_refresh,
        location=location,
        latitude=latitude,
        longitude=longitude,
    )
    return {
        "status": data.get("status", "ok"),
        "available": data.get("available", False),
        "error": data.get("error"),
        "location": data.get("location"),
        "latitude": data.get("latitude"),
        "longitude": data.get("longitude"),
        "source": data.get("source"),
        "attribution": data.get("attribution"),
        "attribution_url": data.get("attribution_url"),
        "is_forecast": True,
        "hourly": data.get("hourly") or (data.get("forecast_24h") or {}).get("hourly") or [],
        "fetched_at": data.get("fetched_at"),
    }


@app.get("/api/weather/daily")
def get_weather_daily_endpoint(
    force_refresh: bool = Query(default=False),
    location: str | None = Query(default=None),
    latitude: float | None = Query(default=None, ge=-90.0, le=90.0),
    longitude: float | None = Query(default=None, ge=-180.0, le=180.0),
) -> dict[str, Any]:
    data = get_weather_forecast(
        force_refresh=force_refresh,
        location=location,
        latitude=latitude,
        longitude=longitude,
    )
    return {
        "status": data.get("status", "ok"),
        "available": data.get("available", False),
        "error": data.get("error"),
        "location": data.get("location"),
        "latitude": data.get("latitude"),
        "longitude": data.get("longitude"),
        "source": data.get("source"),
        "attribution": data.get("attribution"),
        "attribution_url": data.get("attribution_url"),
        "is_forecast": True,
        "daily": data.get("daily") or [],
        "fetched_at": data.get("fetched_at"),
    }


@app.get("/api/weather/location")
def weather_location_get_endpoint(
    q: str | None = Query(default=None),
    count: int = Query(default=8, ge=1, le=15),
) -> dict[str, Any]:
    if q is not None and q.strip():
        try:
            return search_locations(q, count=count)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            return {
                "status": "error",
                "query": q,
                "count": 0,
                "results": [],
                "error": f"Open-Meteo geocoding lookup failed: {exc}",
            }

    farm = get_farm_settings()
    return {
        "status": "ok",
        "location": farm.get("location", "Mandya, Karnataka, India"),
        "district": farm.get("district", "Mandya"),
        "state": farm.get("state", "Karnataka"),
        "latitude": farm.get("latitude", 12.52),
        "longitude": farm.get("longitude", 76.90),
    }


@app.post("/api/weather/location")
def weather_location_update_endpoint(payload: WeatherLocationUpdateRequest) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        cur = get_farm_settings(conn)
        district_val = payload.district or payload.location.split(",")[0].strip() or cur["district"]
        state_val = payload.state or cur["state"]
        conn.execute(
            """
            UPDATE farms
            SET location = ?, district = ?, state = ?, latitude = ?, longitude = ?, updated_at = ?
            WHERE id = 1
            """,
            (
                payload.location.strip(),
                district_val,
                state_val,
                round(float(payload.latitude), 4),
                round(float(payload.longitude), 4),
                now_iso,
            ),
        )
        updated_farm = get_farm_settings(conn)

    # Selecting real farm location exits any explicit test scenario override cleanly
    set_mock_scenario(None)
    clear_weather_cache()
    sync_firebase_node("grow_guardian/farm_settings", updated_farm)
    weather = _attach_weather_alerts_and_persist(get_weather_forecast(force_refresh=True))
    return {"status": "ok", "farm": updated_farm, "weather": weather}


@app.post("/api/weather/scenario")
def update_weather_scenario(payload: WeatherScenarioRequest) -> dict[str, Any]:
    try:
        scenario = set_mock_scenario(payload.scenario)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    weather = get_weather_forecast(force_refresh=True)
    return {"status": "ok", "scenario": scenario, "weather": weather}


if FRONTEND_DIR.exists():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        app,
        host=os.getenv("HOST", "0.0.0.0"),
        port=int(os.getenv("PORT", "8000")),
    )
