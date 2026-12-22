"""Automated end-to-end tests for AgriMind AI backend, AI pipeline, and ESP32 simulator."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend import main as backend_main
from backend.simulate_esp32 import VirtualESP32
from backend.weather_service import set_mock_scenario


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Run tests against an isolated temporary SQLite database and clean env."""
    db_file = tmp_path / "test_agri_data.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    monkeypatch.setenv("OPENWEATHER_API_KEY", "")
    set_mock_scenario("normal_mandya")
    backend_main.init_db()
    with TestClient(backend_main.app) as client:
        yield client
    set_mock_scenario("normal_mandya")


def test_health_and_initial_empty_state(isolated_client: TestClient) -> None:
    resp = isolated_client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    latest = isolated_client.get("/api/latest").json()
    assert latest["has_data"] is False
    assert latest["pump_control"]["control_mode"] == "auto"

    insights = isolated_client.get("/api/ai-insights").json()
    assert insights["has_data"] is False
    assert insights["weather"]["source"] in ("simulator_override", "open_meteo")
    assert "Mandya" in insights["weather"]["location"]


def test_sensor_ingestion_dry_triggers_pump_and_stores_history(isolated_client: TestClient) -> None:
    payload = {
        "device_id": "ESP32_TEST_01",
        "soil_moisture": 31.5,
        "temperature": 31.2,
        "humidity": 52.0,
        "light_percent": 78.0,
        "soil_ph": 6.5,
        "pump_active": False,
    }
    resp = isolated_client.post("/api/sensor-data", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {"status", "pump_command", "duration_sec", "ai_summary"}
    assert body["status"] == "ok"
    assert body["pump_command"] is True
    assert 120 <= body["duration_sec"] <= 900
    assert len(body["ai_summary"]) > 15

    # Verify history and insights endpoints
    hist = isolated_client.get("/api/history?device_id=ESP32_TEST_01").json()
    assert hist["count"] == 1
    assert hist["readings"][0]["soil_moisture"] == 31.5

    insights = isolated_client.get("/api/ai-insights?device_id=ESP32_TEST_01").json()
    assert insights["has_data"] is True
    data = insights["insight"]
    assert data["engine_mode"] == "rule_based"
    assert len(data["step2_crop_plan"]["recommended_crops"]) >= 3
    assert len(data["reasoning_trace"]) == 3
    assert data["step2_crop_plan"]["npk_plan"]["nitrogen_kg_ha"] > 0


def test_rain_forecast_skips_irrigation_even_when_soil_dry(isolated_client: TestClient) -> None:
    set_mock_scenario("rain_expected")
    payload = {
        "device_id": "ESP32_RAIN_TEST",
        "soil_moisture": 33.0,
        "temperature": 25.4,
        "humidity": 82.0,
        "light_percent": 35.0,
        "soil_ph": 6.7,
        "pump_active": False,
    }
    resp = isolated_client.post("/api/sensor-data", json=payload)
    assert resp.status_code == 200
    body = resp.json()
    assert body["pump_command"] is False
    assert body["duration_sec"] == 0
    assert "rain" in body["ai_summary"].lower()

    insights = isolated_client.get("/api/ai-insights?device_id=ESP32_RAIN_TEST").json()["insight"]
    assert insights["step1_field_assessment"]["rain_expected_soon"] is True
    assert any("rain" in a["title"].lower() for a in insights["critical_alerts"])


def test_saturated_soil_keeps_pump_off_and_ph_amendments(isolated_client: TestClient) -> None:
    # Acidic & saturated soil
    resp = isolated_client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_ACID_01",
            "soil_moisture": 68.0,
            "temperature": 27.0,
            "humidity": 70.0,
            "light_percent": 60.0,
            "soil_ph": 5.0,
            "pump_active": False,
        },
    )
    assert resp.status_code == 200
    assert resp.json()["pump_command"] is False
    assert resp.json()["duration_sec"] == 0

    insight = isolated_client.get("/api/ai-insights?device_id=ESP32_ACID_01").json()["insight"]
    amendment = insight["step2_crop_plan"]["npk_plan"]["soil_amendment"].lower()
    assert "lime" in amendment
    assert any("acidic" in a["title"].lower() for a in insight["critical_alerts"])


def test_manual_pump_override_and_auto_restore(isolated_client: TestClient) -> None:
    # Switch to Manual ON
    ov = isolated_client.post(
        "/api/pump-override",
        json={"mode": "manual", "pump_on": True, "duration_sec": 450},
    )
    assert ov.status_code == 200
    assert ov.json()["pump_control"]["control_mode"] == "manual"
    assert ov.json()["pump_control"]["manual_pump_on"] is True

    # Send wet reading that AI would normally keep OFF -> manual ON overrides!
    ingest = isolated_client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_OVR_01",
            "soil_moisture": 72.0,
            "temperature": 26.0,
            "humidity": 68.0,
            "light_percent": 50.0,
            "soil_ph": 6.6,
            "pump_active": False,
        },
    )
    assert ingest.status_code == 200
    body = ingest.json()
    assert body["pump_command"] is True
    assert body["duration_sec"] == 450
    assert "MANUAL OVERRIDE: PUMP ON" in body["ai_summary"]

    insight = isolated_client.get("/api/ai-insights?device_id=ESP32_OVR_01").json()["insight"]
    assert "Manual Override active (PUMP ON)" in insight["step3_irrigation_action"]["decision_reason"]
    assert "does not override farmer manual control" in insight["step3_irrigation_action"]["decision_reason"]

    # Restore Auto AI mode
    restore = isolated_client.post(
        "/api/pump-override",
        json={"mode": "auto", "pump_on": False, "duration_sec": 300},
    )
    assert restore.status_code == 200
    assert restore.json()["pump_control"]["control_mode"] == "auto"


def test_frontend_static_assets_and_cors(isolated_client: TestClient) -> None:
    home = isolated_client.get("/", headers={"Origin": "http://localhost:5173"})
    assert home.status_code == 200
    assert "Grow Guardian" in home.text
    assert "/assets/" in home.text
    assert home.headers.get("access-control-allow-origin") in ("*", "http://localhost:5173")


def test_human_approval_mode_and_countdown_completion(isolated_client: TestClient) -> None:
    # Switch to Human Approval Mode
    mode_resp = isolated_client.post(
        "/api/pump-override",
        json={"action": "set_agent_mode", "agent_mode": "human_approval"},
    )
    assert mode_resp.status_code == 200
    assert mode_resp.json()["pump_control"]["agent_mode"] == "human_approval"

    # Dry soil reading should stay OFF and enter Pending Farmer Approval
    ingest = isolated_client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_MANDYA_01",
            "soil_moisture": 29.0,
            "temperature": 33.0,
            "humidity": 46.0,
            "light_lux": 850.0,
            "soil_ph": 6.5,
            "pump_active": False,
        },
    )
    assert ingest.status_code == 200
    assert ingest.json()["pump_command"] is False
    assert "PENDING FARMER APPROVAL" in ingest.json()["ai_summary"]

    latest = isolated_client.get("/api/latest").json()
    assert latest["pump_control"]["pending_approval"] is True
    assert latest["pump_control"]["pending_duration_sec"] > 0

    # Farmer approves & starts pump
    approve = isolated_client.post(
        "/api/pump-override",
        json={"action": "approve", "mode": "human_approval", "pump_on": True, "duration_sec": 240},
    )
    assert approve.status_code == 200
    ctrl = approve.json()["pump_control"]
    assert ctrl["active_pump_on"] is True
    assert ctrl["pending_approval"] is False
    assert ctrl["remaining_sec"] > 0

    # Complete timer cycle cleanly
    done = isolated_client.post("/api/pump-override", json={"action": "complete"})
    assert done.status_code == 200
    assert done.json()["pump_control"]["active_pump_on"] is False
    sdg = isolated_client.get("/api/sdg-metrics").json()
    assert sdg["completed_cycles"] >= 1


def test_field_scenario_presets_sdg_and_decision_log(isolated_client: TestClient) -> None:
    # 1. Dry Drought triggers pump and syncs simulator
    drought = isolated_client.post("/api/simulate-scenario", json={"scenario": "dry_drought"})
    assert drought.status_code == 200
    assert drought.json()["pump_command"] is True
    assert drought.json()["telemetry"]["water_availability_pct"] == 54.0
    assert drought.json()["telemetry"]["is_simulated"] is True

    sync = isolated_client.get("/api/simulator-sync").json()
    assert sync["has_override"] is True
    assert sync["state"]["soil_moisture"] == 28.0
    assert isolated_client.get("/api/simulator-sync").json()["has_override"] is False

    # 2. Rain Incoming holds pump OFF despite 35% moisture
    rain = isolated_client.post("/api/simulate-scenario", json={"scenario": "rain_incoming"})
    assert rain.status_code == 200
    assert rain.json()["pump_command"] is False
    assert "rain" in rain.json()["ai_summary"].lower()

    # 3. Heatwave Stress triggers irrigation at 41C & 1100 lux
    heat = isolated_client.post("/api/simulate-scenario", json={"scenario": "heatwave_stress"})
    assert heat.status_code == 200
    assert heat.json()["pump_command"] is True

    sdg = isolated_client.get("/api/sdg-metrics").json()
    assert sdg["rain_delay_events"] >= 1

    log = isolated_client.get("/api/decision-log?limit=10").json()
    assert log["count"] >= 3
    assert any(e["event_type"] == "rain_delay" for e in log["events"])


def test_event_driven_decision_log_deduplication(isolated_client: TestClient) -> None:
    # Three consecutive dry pings -> only 1 Pump ON event logged (no spam!)
    for moist in (35.0, 39.0, 44.0):
        resp = isolated_client.post(
            "/api/sensor-data",
            json={
                "device_id": "ESP32_DEDUP",
                "soil_moisture": moist,
                "temperature": 29.0,
                "humidity": 60.0,
                "light_lux": 640.0,
                "soil_ph": 6.5,
                "pump_active": moist > 36.0,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["pump_command"] is True

    log1 = isolated_client.get("/api/decision-log?limit=8").json()
    pump_events = [e for e in log1["events"] if e["event_type"] == "pump_triggered"]
    assert len(pump_events) == 1

    # Soil reaches 62% -> Cycle Completed logged once; repeated 64% & 63% log Optimal Standby only once
    for moist in (62.0, 64.0, 63.0):
        resp = isolated_client.post(
            "/api/sensor-data",
            json={
                "device_id": "ESP32_DEDUP",
                "soil_moisture": moist,
                "temperature": 29.0,
                "humidity": 62.0,
                "light_lux": 640.0,
                "soil_ph": 6.5,
                "pump_active": False,
            },
        )
        assert resp.status_code == 200
        assert resp.json()["pump_command"] is False

    log2 = isolated_client.get("/api/decision-log?limit=8").json()
    completed = [e for e in log2["events"] if e["event_type"] == "cycle_completed"]
    optimal = [e for e in log2["events"] if e["event_type"] == "optimal_hold"]
    assert len(completed) == 1
    assert len(optimal) == 1


def test_virtual_esp32_physics_loop() -> None:
    esp = VirtualESP32(device_id="SIM_UNIT", initial_moisture=38.0, initial_ph=6.5, initial_water_pct=76.0)
    p1 = esp.build_payload()
    assert set(p1.keys()) == {
        "device_id",
        "soil_moisture",
        "temperature",
        "humidity",
        "soil_ph",
        "water_availability_pct",
        "pump_active",
        "is_simulated",
    }
    assert p1["water_availability_pct"] == 76.0
    assert p1["is_simulated"] is True
    esp.apply_command(True, 240)
    esp.step_physics()
    assert esp.pump_active is True
    assert esp.soil_moisture > 38.0


def test_farmer_chatbot_offline_multilingual_context(
    isolated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Avoid live Mandi network waits in unit tests
    from backend import agent_service, crop_recommendation, mandi_service

    fake_comm = lambda state="Karnataka", force_refresh=False: {
        "status": "ok",
        "state": state,
        "count": 1,
        "commodities": [{"commodity": "Tomato", "markets": 2, "lowest_modal_price": 2000, "highest_modal_price": 4000, "lowest_price_per_kg": 20.0, "highest_price_per_kg": 40.0, "reporting_date": "2026-12-07"}],
        "retrieved_at": "2026-12-07T00:00:00Z",
        "cached": False,
        "error": None,
    }
    fake_price = lambda **kwargs: {
        "status": "ok",
        "state": "Karnataka",
        "commodity": kwargs.get("commodity") or "Tomato",
        "district": "Mandya",
        "market": "Mandya APMC",
        "reporting_date": "2026-12-07",
        "retrieved_at": "2026-12-07T00:00:00Z",
        "count": 1,
        "records": [{"commodity": kwargs.get("commodity") or "Tomato", "state": "Karnataka", "district": "Mandya", "market": "Mandya APMC", "variety": "Hybrid", "grade": "FAQ", "min_price": 2200.0, "max_price": 2800.0, "modal_price": 2500.0, "price_per_quintal": 2500.0, "price_per_kg": 25.0, "min_price_per_kg": 22.0, "max_price_per_kg": 28.0, "reporting_date": "2026-12-07", "retrieved_at": "2026-12-07T00:00:00Z"}],
        "districts": ["Mandya"],
        "markets": ["Mandya APMC"],
        "cached": False,
        "error": None,
    }
    for mod in (mandi_service, crop_recommendation, agent_service):
        if hasattr(mod, "fetch_mandi_commodities"):
            monkeypatch.setattr(mod, "fetch_mandi_commodities", fake_comm)
        if hasattr(mod, "fetch_mandi_prices"):
            monkeypatch.setattr(mod, "fetch_mandi_prices", fake_price)

    empty_chat = isolated_client.post(
        "/api/chat",
        json={"message": "Should I irrigate today?", "language": "en", "history": []},
    )
    assert empty_chat.status_code == 200
    empty_data = empty_chat.json()
    assert empty_data["engine_mode"] == "tool_grounded"
    assert empty_data["language"] == "en"
    assert len(empty_data["reply"]) > 10

    ingest = isolated_client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_CHAT_TEST",
            "soil_moisture": 34.0,
            "temperature": 31.0,
            "humidity": 55.0,
            "soil_ph": 6.4,
            "pump_active": False,
        },
    )
    assert ingest.status_code == 200

    en_resp = isolated_client.post(
        "/api/agent/chat",
        json={"message": "Which vegetable should I grow in Mandya?", "language": "en", "history": []},
    )
    assert en_resp.status_code == 200
    en_json = en_resp.json()
    assert en_json["engine_mode"] == "tool_grounded"
    assert "recommend_crops" in en_json["tools_used"]
    assert "34.0%" in en_json["reply"]

    kn_resp = isolated_client.post(
        "/api/agent/chat",
        json={"message": "Which vegetable should I grow in Mandya?", "language": "kn", "history": []},
    )
    assert kn_resp.status_code == 200
    assert kn_resp.json()["language"] == "kn"
    assert any("\u0c80" <= ch <= "\u0cff" for ch in kn_resp.json()["reply"])

    hi_resp = isolated_client.post(
        "/api/agent/chat",
        json={"message": "Which vegetable should I grow in Mandya?", "language": "hi", "history": []},
    )
    assert hi_resp.status_code == 200
    assert hi_resp.json()["language"] == "hi"
    assert any("\u0900" <= ch <= "\u097f" for ch in hi_resp.json()["reply"])

    ds_resp = isolated_client.get("/api/chatbot-dataset/summary")
    assert ds_resp.status_code == 200
    ds = ds_resp.json()
    assert ds["loaded"] is True
    assert ds["total_records"] == 1000
    assert ds["pump_on_events"] == 337


def test_openai_and_ollama_agent_pipeline_mocked(
    isolated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json
    from backend import agent_engine, agent_service

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-valid-mock-key-123456")

    sample_sensor = {
        "soil_moisture": 31.0,
        "temperature": 30.0,
        "humidity": 52.0,
        "soil_ph": 6.5,
        "pump_active": False,
    }
    weather_stub = {
        "rain_probability_24h": 10.0,
        "expected_rain_mm_24h": 0.0,
        "rain_expected_soon": False,
    }
    step1 = agent_engine.step1_field_and_climate_assessment(sample_sensor, [], weather_stub)
    step2 = agent_engine.step2_crop_and_resource_planning(sample_sensor, step1)
    step3_bundle = agent_engine.step3_autonomous_irrigation_planner(sample_sensor, step1, step2)
    structured_payload = {
        "step1_field_assessment": step1,
        "step2_crop_plan": step2,
        "step3_irrigation_action": {
            **step3_bundle["step3_irrigation_action"],
            "pump_command": True,
            "duration_sec": 5000,
        },
        "critical_alerts": step3_bundle["critical_alerts"],
        "reasoning_trace": step3_bundle["reasoning_trace"],
        "ai_summary": "OpenAI verified dry root zone at 31% moisture; activating pump safely.",
    }

    monkeypatch.setattr(agent_engine, "_call_openai_chat", lambda *a, **kw: json.dumps(structured_payload))

    ingest = isolated_client.post(
        "/api/sensor-data",
        json={"device_id": "ESP32_OPENAI_TEST", **sample_sensor},
    )
    assert ingest.status_code == 200
    assert ingest.json()["pump_command"] is True
    assert ingest.json()["duration_sec"] == 900  # Clamped by max_runtime_safety_sec (900s)

    insights = isolated_client.get("/api/ai-insights?device_id=ESP32_OPENAI_TEST").json()
    assert insights["insight"]["engine_mode"] == "openai"

    # Mock local Ollama tool-calling agent response cleanly
    monkeypatch.setattr(
        agent_service,
        "_call_ollama_agent",
        lambda **kw: ("Grow Tomato in Mandya based on 31% moisture and Rs 25/kg market rate.", ["get_farm_sensors", "recommend_crops"]),
    )
    ollama_chat = isolated_client.post(
        "/api/agent/chat",
        json={"message": "What vegetable should I grow?", "language": "en", "history": []},
    )
    assert ollama_chat.status_code == 200
    assert ollama_chat.json()["engine_mode"] == "ollama"
    assert "recommend_crops" in ollama_chat.json()["tools_used"]


def test_mandi_service_analytics_ml_crop_and_emergency_stop(
    isolated_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend import crop_recommendation, mandi_service, price_analysis

    # 1. Mock real api.dharun.dev multi-date responses across last 5 days dynamically
    from datetime import datetime, timedelta, timezone

    today_utc = datetime.now(timezone.utc).date()
    d_list = [(today_utc - timedelta(days=offset)).strftime("%Y-%m-%d") for offset in range(4, -1, -1)]
    mock_dates = {
        d_list[0]: 2000,
        d_list[1]: 2200,
        d_list[2]: 2400,
        d_list[3]: 2600,
        d_list[4]: 2800,
    }
    latest_d = d_list[-1]
    fake_comms = lambda state="Karnataka", force_refresh=False: {
        "status": "ok",
        "state": state,
        "count": 2,
        "commodities": [
            {"commodity": "Tomato", "markets": 4, "lowest_modal_price": 2000, "highest_modal_price": 2800, "lowest_price_per_kg": 20.0, "highest_price_per_kg": 28.0, "reporting_date": latest_d},
            {"commodity": "Onion", "markets": 5, "lowest_modal_price": 3000, "highest_modal_price": 3500, "lowest_price_per_kg": 30.0, "highest_price_per_kg": 35.0, "reporting_date": latest_d},
        ],
        "retrieved_at": f"{latest_d}T00:00:00Z",
        "cached": False,
        "error": None,
    }

    def fake_prices(**kwargs):
        d = kwargs.get("date") or latest_d
        comm = kwargs.get("commodity") or "Tomato"
        if d not in mock_dates:
            return {
                "status": "empty", "state": "Karnataka", "commodity": comm, "reporting_date": d,
                "retrieved_at": f"{latest_d}T00:00:00Z", "count": 0, "records": [], "districts": [], "markets": [], "cached": False, "error": "Empty"
            }
        modal = float(mock_dates[d]) if comm == "Tomato" else 3200.0
        return {
            "status": "ok",
            "state": "Karnataka",
            "commodity": comm,
            "reporting_date": d,
            "retrieved_at": f"{latest_d}T00:00:00Z",
            "count": 1,
            "records": [{
                "commodity": comm,
                "state": "Karnataka",
                "district": "Mandya",
                "market": "Mandya APMC",
                "variety": "FAQ",
                "grade": "Medium",
                "min_price": modal - 200,
                "max_price": modal + 200,
                "modal_price": modal,
                "price_per_quintal": modal,
                "price_per_kg": round(modal / 100.0, 2),
                "min_price_per_kg": round((modal - 200) / 100.0, 2),
                "max_price_per_kg": round((modal + 200) / 100.0, 2),
                "reporting_date": d,
                "retrieved_at": f"{latest_d}T00:00:00Z",
            }],
            "districts": ["Mandya"],
            "markets": ["Mandya APMC"],
            "cached": False,
            "error": None,
        }

    for mod in (mandi_service, price_analysis, crop_recommendation):
        if hasattr(mod, "fetch_mandi_commodities"):
            monkeypatch.setattr(mod, "fetch_mandi_commodities", fake_comms)
        if hasattr(mod, "fetch_mandi_prices"):
            monkeypatch.setattr(mod, "fetch_mandi_prices", fake_prices)

    # Clear lru/hist calls through price_analysis -> verify Scikit-learn LinearRegression forecast succeeds with 5 real dates
    analytics = isolated_client.get("/api/mandi/analytics?commodity=Tomato&days=7").json()
    assert analytics["available_days"] == 5
    assert analytics["latest_price_per_kg"] == 28.0
    assert analytics["forecast"]["available"] is True
    assert analytics["forecast"]["points"][0]["predicted_price_per_kg"] > 28.0

    # Verify ML Crop Advisor ranks and returns profitability math
    rec_resp = isolated_client.post(
        "/api/crop/recommend",
        json={"soil_moisture": 54.0, "temperature": 26.0, "humidity": 65.0, "soil_ph": 6.5, "water_availability_pct": 85.0},
    )
    assert rec_resp.status_code == 200
    recs = rec_resp.json()["recommendations"]
    assert len(recs) >= 2
    assert recs[0]["is_best_recommendation"] is True
    assert recs[0]["estimated_profit_inr"] is not None

    # Verify Emergency STOP safety interlock
    estop = isolated_client.post("/api/irrigation/manual", json={"action": "emergency_stop"})
    assert estop.status_code == 200
    assert estop.json()["pump_control"]["emergency_stop"] is True

    blocked_on = isolated_client.post("/api/irrigation/manual", json={"action": "pump_on", "duration_sec": 300})
    assert blocked_on.json()["status"] == "blocked"

    cleared = isolated_client.post("/api/irrigation/manual", json={"action": "clear_emergency_stop"})
    assert cleared.json()["pump_control"]["emergency_stop"] is False

    # Verify Alerts, Reports & Settings endpoints
    assert isolated_client.get("/api/alerts").json()["unread_count"] >= 1
    assert isolated_client.get("/api/reports/summary").status_code == 200
    assert isolated_client.get("/api/settings").status_code == 200


def test_growth_lifecycle_optimization_exports_weather_and_advisor_extensions(
    isolated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend import crop_recommendation, mandi_service, price_analysis, weather_service

    # 1. Sensor history timeframe filter (24h / 7d / 30d)
    ing_resp = isolated_client.post(
        "/api/sensor-data",
        json={
            "device_id": "ESP32_RANGE_01",
            "soil_moisture": 44.0,
            "temperature": 29.0,
            "humidity": 61.0,
            "soil_ph": 6.5,
            "water_availability_pct": 80.0,
            "pump_active": False,
            "is_simulated": True,
        },
    )
    assert ing_resp.status_code == 200
    h24 = isolated_client.get("/api/sensors/history?range=24h").json()
    assert h24["count"] >= 1
    assert h24["range"] == "24h"

    # 2. Crop Growth Lifecycle CRUD + fertilizer activity
    assert isolated_client.get("/api/crops/lifecycle").json()["count"] == 0
    created = isolated_client.post(
        "/api/crops/lifecycle",
        json={
            "crop_name": "Tomato",
            "variety": "Arka Rakshak F1",
            "area_acres": 2.0,
            "soil_type": "Red Loam",
            "planting_date": "2026-11-01",
            "expected_harvest_date": "2027-01-20",
            "notes": "Plot A drip system",
        },
    )
    assert created.status_code == 200
    crop_id = created.json()["crop"]["id"]
    assert created.json()["crop"]["current_stage_name"] == "Seed Preparation"

    staged = isolated_client.patch(
        f"/api/crops/lifecycle/{crop_id}",
        json={"current_stage_index": 3},
    )
    assert staged.status_code == 200
    assert staged.json()["crop"]["current_stage_name"] == "Vegetative Growth"
    assert staged.json()["crop"]["progress_pct"] == 50.0

    act = isolated_client.post(
        f"/api/crops/lifecycle/{crop_id}/activity",
        json={
            "activity_type": "fertilizer",
            "title": "NPK 19:19:19 Drip",
            "quantity": 25.0,
            "unit": "kg",
        },
    )
    assert act.status_code == 200
    assert any(
        a["activity_type"] == "fertilizer" and a["quantity"] == 25.0
        for a in act.json()["crop"]["activities"]
    )

    # 3. Resource Optimization summary
    opt = isolated_client.get("/api/optimization/summary").json()
    assert opt["status"] == "ok"
    assert opt["fertilizer_usage"]["logged_applications"] == 1
    assert opt["fertilizer_usage"]["total_applied_kg"] == 25.0
    assert len(opt["ai_suggestions"]) >= 2

    # 4. CSV & PDF Report Exports
    csv_resp = isolated_client.get("/api/reports/export?report_type=crop&format=csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "Tomato" in csv_resp.text

    pdf_resp = isolated_client.get("/api/reports/export?report_type=sensor&format=pdf")
    assert pdf_resp.status_code == 200
    assert "application/pdf" in pdf_resp.headers["content-type"]
    assert pdf_resp.content.startswith(b"%PDF-1.4")

    # 5. Settings (simulation_mode & sensor_interval_sec)
    upd = isolated_client.post(
        "/api/settings",
        json={"simulation_mode": True, "sensor_interval_sec": 10},
    )
    assert upd.status_code == 200
    assert upd.json()["farm"]["simulation_mode"] is True
    assert upd.json()["farm"]["sensor_interval_sec"] == 10

    # 6. Weather Monitoring location query
    monkeypatch.setattr(
        weather_service,
        "search_locations",
        lambda q, count=8: {
            "status": "ok",
            "query": q,
            "count": 1,
            "results": [{"name": q, "admin1": "Karnataka", "country": "India", "country_code": "IN", "latitude": 12.2958, "longitude": 76.6394, "display_name": f"{q}, Karnataka, India"}],
        },
    )
    monkeypatch.setattr(
        weather_service,
        "_fetch_open_meteo_by_coords",
        lambda latitude, longitude, location_label: {
            "status": "ok",
            "available": True,
            "error": None,
            "location": location_label,
            "latitude": latitude,
            "longitude": longitude,
            "source": "open_meteo",
            "provider": "Open-Meteo Free Weather API",
            "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
            "attribution_url": "https://open-meteo.com/",
            "scenario": "live",
            "fetched_at": "2026-12-07T00:00:00+00:00",
            "current": {"temp_c": 27.5, "humidity_percent": 60, "rainfall_mm": 0.0, "rain_probability_percent": 15.0, "wind_speed_kmh": 10.4, "max_temp_c": 29.0, "min_temp_c": 20.0, "uv_index": 5.5, "condition": "Sunny / Clear Sky", "icon": "sunny", "is_forecast": False},
            "forecast_24h": {"rain_probability_percent": 15.0, "expected_rain_mm": 0.0, "max_temp_c": 29.0, "min_temp_c": 20.0, "summary": "Clear skies in Mysuru.", "hourly": [], "slots": []},
            "hourly": [],
            "daily": [],
        },
    )
    w_resp = isolated_client.get("/api/weather?location=Mysuru")
    assert w_resp.status_code == 200
    assert w_resp.json()["location"].startswith("Mysuru")
    assert w_resp.json()["current"]["wind_speed_kmh"] == 10.4

    # 7. Crop recommendation scaling with area_acres, soil_type, NPK + price highlights + chat profitability tool
    fake_comms = lambda state="Karnataka", force_refresh=False: {
        "status": "ok",
        "state": state,
        "count": 2,
        "commodities": [
            {"commodity": "Tomato", "markets": 4, "lowest_modal_price": 2000, "highest_modal_price": 2800, "lowest_price_per_kg": 20.0, "highest_price_per_kg": 28.0, "reporting_date": "2026-12-07"},
            {"commodity": "Onion", "markets": 5, "lowest_modal_price": 3000, "highest_modal_price": 3500, "lowest_price_per_kg": 30.0, "highest_price_per_kg": 35.0, "reporting_date": "2026-12-07"},
        ],
        "retrieved_at": "2026-12-07T00:00:00Z",
        "cached": False,
        "error": None,
    }
    fake_prices = lambda **kwargs: {
        "status": "ok",
        "state": "Karnataka",
        "commodity": kwargs.get("commodity") or "Tomato",
        "reporting_date": "2026-12-07",
        "retrieved_at": "2026-12-07T00:00:00Z",
        "count": 1,
        "records": [{
            "commodity": kwargs.get("commodity") or "Tomato",
            "state": "Karnataka",
            "district": "Mandya",
            "market": "Mandya APMC",
            "variety": "FAQ",
            "grade": "Medium",
            "min_price": 2400,
            "max_price": 3000,
            "modal_price": 2800 if (kwargs.get("commodity") or "Tomato") == "Tomato" else 3400,
            "price_per_quintal": 2800 if (kwargs.get("commodity") or "Tomato") == "Tomato" else 3400,
            "price_per_kg": 28.0 if (kwargs.get("commodity") or "Tomato") == "Tomato" else 34.0,
            "min_price_per_kg": 24.0,
            "max_price_per_kg": 30.0,
            "reporting_date": "2026-12-07",
            "retrieved_at": "2026-12-07T00:00:00Z",
        }],
        "districts": ["Mandya"],
        "markets": ["Mandya APMC"],
        "cached": False,
        "error": None,
    }
    for mod in (mandi_service, price_analysis, crop_recommendation):
        if hasattr(mod, "fetch_mandi_commodities"):
            monkeypatch.setattr(mod, "fetch_mandi_commodities", fake_comms)
        if hasattr(mod, "fetch_mandi_prices"):
            monkeypatch.setattr(mod, "fetch_mandi_prices", fake_prices)

    rec_scaled = isolated_client.post(
        "/api/crop/recommend",
        json={
            "soil_moisture": 52.0,
            "temperature": 26.5,
            "humidity": 65.0,
            "soil_ph": 6.6,
            "water_availability_pct": 85.0,
            "soil_type": "Red Loam",
            "area_acres": 2.0,
            "nitrogen_n": 110.0,
            "phosphorus_p": 65.0,
            "potassium_k": 70.0,
        },
    ).json()
    assert rec_scaled["farm_conditions_used"]["soil_type"] == "Red Loam"
    assert rec_scaled["farm_conditions_used"]["cultivation_area_acres"] == 2.0
    assert rec_scaled["recommendations"][0]["cultivation_area_acres"] == 2.0

    cards_snap = isolated_client.get("/api/mandi/cards").json()
    assert cards_snap["highlights"]["highest_priced"] is not None
    assert cards_snap["highlights"]["lowest_priced"] is not None

    chat_cmp = isolated_client.post(
        "/api/agent/chat",
        json={"message": "Compare profitability and highest lowest market prices", "language": "en"},
    ).json()
    assert chat_cmp["status"] == "ok"
    assert len(chat_cmp["reply"]) > 20
    assert "compare_vegetables_profitability" in chat_cmp["tools_used"]
    assert "get_market_price_leaders" in chat_cmp["tools_used"]

    # Clean delete crop lifecycle
    assert isolated_client.delete(f"/api/crops/lifecycle/{crop_id}").status_code == 200


def test_open_meteo_endpoints_geocoding_alerts_and_error_handling(
    isolated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend import crop_recommendation, mandi_service, price_analysis, weather_service

    # Exit test scenario override to exercise genuine Open-Meteo integration path
    set_mock_scenario(None)
    weather_service.clear_weather_cache()

    fake_om_payload = {
        "current": {
            "time": "2026-12-08T10:00",
            "temperature_2m": 31.4,
            "relative_humidity_2m": 28,
            "rain": 1.2,
            "precipitation": 1.2,
            "weather_code": 63,
            "wind_speed_10m": 32.5,
            "uv_index": 7.2,
            "cloud_cover": 75,
        },
        "hourly": {
            "time": [f"2026-12-08T{h:02d}:00" for h in range(24)],
            "temperature_2m": [24.0 + (h % 12) * 0.8 for h in range(24)],
            "relative_humidity_2m": [65 - (h % 6) * 4 for h in range(24)],
            "precipitation_probability": [82 if 10 <= h <= 16 else 25 for h in range(24)],
            "rain": [3.5 if 10 <= h <= 16 else 0.0 for h in range(24)],
            "wind_speed_10m": [32.5 if h == 10 else 14.0 for h in range(24)],
            "uv_index": [7.2 if 10 <= h <= 15 else 1.0 for h in range(24)],
            "weather_code": [63 if 10 <= h <= 16 else 2 for h in range(24)],
        },
        "daily": {
            "time": [f"2026-12-{8 + d:02d}" for d in range(7)],
            "weather_code": [63, 2, 0, 1, 80, 95, 2],
            "temperature_2m_max": [33.0, 31.5, 32.0, 30.8, 29.0, 28.5, 31.0],
            "temperature_2m_min": [21.0, 20.5, 19.8, 20.2, 21.0, 20.8, 20.0],
            "precipitation_sum": [24.5, 1.2, 0.0, 0.5, 12.0, 30.0, 0.0],
            "precipitation_probability_max": [85, 20, 10, 15, 70, 90, 20],
            "wind_speed_10m_max": [34.0, 15.0, 12.0, 14.0, 22.0, 38.0, 16.0],
            "uv_index_max": [7.2, 8.0, 8.4, 7.8, 6.5, 5.2, 7.9],
        },
    }

    fake_geo_payload = {
        "results": [
            {
                "id": 1262321,
                "name": "Mysuru",
                "admin1": "Karnataka",
                "country": "India",
                "country_code": "IN",
                "latitude": 12.2979,
                "longitude": 76.6393,
                "population": 887446,
                "timezone": "Asia/Kolkata",
            }
        ]
    }

    def fake_http_get(url: str, params: dict, timeout_sec: float = 8.0):
        if "geocoding-api.open-meteo.com" in url:
            if "unknown" in str(params.get("name", "")).lower():
                return {"results": []}
            return fake_geo_payload
        assert "api.open-meteo.com" in url
        return fake_om_payload

    monkeypatch.setattr(weather_service, "_http_get_json", fake_http_get)

    # 1. GET /api/weather/current & alerts check (Heavy Rain + Wind + Low Humidity)
    cur_resp = isolated_client.get("/api/weather/current")
    assert cur_resp.status_code == 200
    cur_data = cur_resp.json()
    assert cur_data["available"] is True
    assert cur_data["source"] == "open_meteo"
    assert "Open-Meteo.com" in cur_data["attribution"]
    assert cur_data["is_forecast"] is False
    assert cur_data["current"]["temp_c"] == 31.4
    assert cur_data["current"]["uv_index"] == 7.2
    assert cur_data["current"]["max_temp_c"] == 33.0
    assert cur_data["current"]["min_temp_c"] == 21.0
    alert_titles = [a["title"] for a in cur_data["alerts"]]
    assert "Heavy Rainfall Expected" in alert_titles
    assert "Strong Wind Advisory" in alert_titles
    assert "Low Relative Humidity" in alert_titles

    # 2. GET /api/weather/forecast, /hourly, /daily
    fc = isolated_client.get("/api/weather/forecast").json()
    assert fc["available"] is True
    assert len(fc["daily"]) == 7

    hr = isolated_client.get("/api/weather/hourly").json()
    assert hr["is_forecast"] is True
    assert len(hr["hourly"]) == 14  # from hour 10..23

    dl = isolated_client.get("/api/weather/daily").json()
    assert dl["is_forecast"] is True
    assert len(dl["daily"]) == 7
    assert dl["daily"][5]["icon"] == "thunderstorm"

    # 3. GET & POST /api/weather/location
    loc_search = isolated_client.get("/api/weather/location?q=Mysuru").json()
    assert loc_search["count"] == 1
    assert loc_search["results"][0]["latitude"] == 12.2979

    invalid_q = isolated_client.get("/api/weather/location?q=X")
    assert invalid_q.status_code == 400

    loc_update = isolated_client.post(
        "/api/weather/location",
        json={
            "location": "Mysuru, Karnataka, India",
            "latitude": 12.2979,
            "longitude": 76.6393,
            "district": "Mysuru",
            "state": "Karnataka",
        },
    ).json()
    assert loc_update["farm"]["latitude"] == 12.2979
    assert loc_update["weather"]["location"] == "Mysuru, Karnataka, India"

    # 4. Crop Advisor consumes weather_context_used alongside soil metrics
    fake_comms = lambda state="Karnataka", force_refresh=False: {
        "status": "ok",
        "state": state,
        "count": 1,
        "commodities": [{"commodity": "Tomato", "markets": 2, "lowest_modal_price": 2200, "highest_modal_price": 2800, "lowest_price_per_kg": 22.0, "highest_price_per_kg": 28.0, "reporting_date": "2026-12-08"}],
        "retrieved_at": "2026-12-08T00:00:00Z",
        "cached": False,
        "error": None,
    }
    fake_prices = lambda **kwargs: {
        "status": "ok",
        "state": "Karnataka",
        "commodity": kwargs.get("commodity") or "Tomato",
        "reporting_date": "2026-12-08",
        "retrieved_at": "2026-12-08T00:00:00Z",
        "count": 1,
        "records": [{"commodity": "Tomato", "state": "Karnataka", "district": "Mysuru", "market": "Mysuru APMC", "variety": "FAQ", "grade": "Medium", "min_price": 2200, "max_price": 2800, "modal_price": 2600, "price_per_quintal": 2600, "price_per_kg": 26.0, "min_price_per_kg": 22.0, "max_price_per_kg": 28.0, "reporting_date": "2026-12-08", "retrieved_at": "2026-12-08T00:00:00Z"}],
        "districts": ["Mysuru"],
        "markets": ["Mysuru APMC"],
        "cached": False,
        "error": None,
    }
    for mod in (mandi_service, price_analysis, crop_recommendation):
        if hasattr(mod, "fetch_mandi_commodities"):
            monkeypatch.setattr(mod, "fetch_mandi_commodities", fake_comms)
        if hasattr(mod, "fetch_mandi_prices"):
            monkeypatch.setattr(mod, "fetch_mandi_prices", fake_prices)

    crop_rec = isolated_client.post(
        "/api/crop/recommend",
        json={"soil_moisture": 50.0, "temperature": 27.0, "humidity": 65.0, "soil_ph": 6.5, "water_availability_pct": 80.0},
    ).json()
    assert crop_rec["weather_context_used"]["wind_speed_kmh"] == 32.5
    assert crop_rec["weather_context_used"]["rain_probability_pct"] == 82.0

    # 5. Network failure returns graceful unavailable error (no fake data)
    weather_service.clear_weather_cache()
    monkeypatch.setattr(
        weather_service,
        "_http_get_json",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("Network timeout")),
    )
    err_resp = isolated_client.get("/api/weather/current?force_refresh=true").json()
    assert err_resp["available"] is False
    assert err_resp["status"] == "error"
    assert err_resp["current"] is None


def test_min_3_crops_market_saturation_distribution_and_crop_rotation(
    isolated_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from backend import crop_recommendation, mandi_service, price_analysis

    # Mock Mandi API returning ONLY 1 active commodity (Tomato) to test minimum-3 crop guarantee
    fake_comms = lambda state="Karnataka", force_refresh=False: {
        "status": "ok",
        "state": state,
        "count": 1,
        "commodities": [{"commodity": "Tomato", "markets": 3, "lowest_modal_price": 1800, "highest_modal_price": 2400, "lowest_price_per_kg": 18.0, "highest_price_per_kg": 24.0, "reporting_date": "2026-12-18"}],
        "retrieved_at": "2026-12-18T00:00:00Z",
        "cached": False,
        "error": None,
    }
    fake_prices = lambda **kwargs: {
        "status": "ok" if kwargs.get("commodity") == "Tomato" else "empty",
        "state": "Karnataka",
        "commodity": kwargs.get("commodity") or "Tomato",
        "reporting_date": "2026-12-18",
        "retrieved_at": "2026-12-18T00:00:00Z",
        "count": 1 if kwargs.get("commodity") == "Tomato" else 0,
        "records": (
            [{
                "commodity": "Tomato",
                "state": "Karnataka",
                "district": "Mandya",
                "market": "Mandya APMC",
                "variety": "FAQ",
                "grade": "Medium",
                "min_price": 1800,
                "max_price": 2400,
                "modal_price": 2100,
                "price_per_quintal": 2100,
                "price_per_kg": 21.0,
                "min_price_per_kg": 18.0,
                "max_price_per_kg": 24.0,
                "reporting_date": "2026-12-18",
                "retrieved_at": "2026-12-18T00:00:00Z",
            }]
            if kwargs.get("commodity") == "Tomato"
            else []
        ),
        "districts": ["Mandya"],
        "markets": ["Mandya APMC"],
        "cached": False,
        "error": None,
    }
    for mod in (mandi_service, price_analysis, crop_recommendation):
        if hasattr(mod, "fetch_mandi_commodities"):
            monkeypatch.setattr(mod, "fetch_mandi_commodities", fake_comms)
        if hasattr(mod, "fetch_mandi_prices"):
            monkeypatch.setattr(mod, "fetch_mandi_prices", fake_prices)

    # 1. Verify minimum >= 3 crops returned even when harsh conditions + only 1 Mandi commodity reported
    rec_resp = isolated_client.post(
        "/api/crop/recommend",
        json={
            "soil_moisture": 31.0,
            "temperature": 37.5,
            "humidity": 38.0,
            "soil_ph": 5.3,
            "water_availability_pct": 25.0,
            "district": "Mandya",
        },
    )
    assert rec_resp.status_code == 200
    body = rec_resp.json()
    recs = body["recommendations"]
    assert len(recs) >= 3
    for r in recs:
        assert 0 <= r["suitability_score"] <= 100
        assert r["market_risk_level"] in ("Low", "Moderate", "High")
        assert r["crop_tag"]

    # 2. Verify Regional Crop Distribution seeding & MARKET SATURATION alert persistence (>35%)
    dist = isolated_client.get("/api/crops/distribution?state=Karnataka&district=Mandya").json()
    assert dist["total_registered_farmers"] > 0
    assert any(d["crop_name"] == "Tomato" and d["status"] == "Oversaturated" for d in dist["distribution"])
    assert any(a["crop_name"] == "Tomato" for a in dist["saturation_alerts"])

    # Confirm MARKET SATURATION alerts fed into persistent /api/alerts
    alerts_data = isolated_client.get("/api/alerts").json()
    assert any(al["category"] == "MARKET SATURATION" for al in alerts_data["alerts"])

    # Saturated crop ("Tomato") should automatically carry High Market Risk
    tomato_rec = next((r for r in recs if r["vegetable"] == "Tomato"), None)
    if tomato_rec is not None:
        assert tomato_rec["market_risk_level"] == "High"
        assert tomato_rec["is_saturated"] is True

    # Register additional crop count dynamically via endpoint
    reg_upd = isolated_client.post(
        "/api/crops/distribution/register",
        json={"state": "Karnataka", "district": "Mandya", "crop_name": "Beans", "registered_farmers": 250},
    ).json()
    assert any(d["crop_name"] == "Beans" and d["status"] == "Oversaturated" for d in reg_upd["distribution"])

    # 3. Verify Historical Crop Rotation CRUD & rotation influence on scores
    rot_init = isolated_client.get("/api/crops/rotation").json()
    assert rot_init["count"] >= 1

    # Add Tomato as immediately preceding harvest (Solanaceae mono-crop) -> Tomato penalized & Beans boosted
    added_rot = isolated_client.post(
        "/api/crops/rotation",
        json={
            "crop_name": "Tomato",
            "season": "Kharif",
            "year": 2027,
            "start_date": "2027-06-01",
            "end_date": "2027-08-30",
            "yield_notes": "Baseline seasonal yield",
        },
    )
    assert added_rot.status_code == 200
    rot_id = added_rot.json()["record"]["id"]

    rec_after_rot = isolated_client.post(
        "/api/crop/recommend",
        json={
            "soil_moisture": 54.0,
            "temperature": 26.0,
            "humidity": 65.0,
            "soil_ph": 6.5,
            "water_availability_pct": 85.0,
            "district": "Mandya",
        },
    ).json()
    assert rec_after_rot["rotation_context"]["previous_crop"] == "Tomato"
    t_card = next(r for r in rec_after_rot["recommendations"] if r["vegetable"] == "Tomato")
    assert t_card["rotation_status"] == "caution"
    assert "Mono-cropping" in (t_card["rotation_note"] or "")

    assert isolated_client.delete(f"/api/crops/rotation/{rot_id}").status_code == 200



