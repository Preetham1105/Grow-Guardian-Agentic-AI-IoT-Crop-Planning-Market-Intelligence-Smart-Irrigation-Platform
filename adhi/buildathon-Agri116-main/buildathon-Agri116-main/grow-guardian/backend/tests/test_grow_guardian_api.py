from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.firebase_client import rtdb
from app.main import app
from app.services.seed_service import seed_firebase_if_empty


def test_grow_guardian_end_to_end():
    rtdb.switch_to_memory_mode()
    seed_firebase_if_empty()

    client = TestClient(app)

    # 1. Health & Dashboard Overview
    assert client.get("/api/health").status_code == 200
    ov = client.get("/api/dashboard/overview?farm_id=farm-mandya-01")
    assert ov.status_code == 200, ov.text
    ov_json = ov.json()
    assert ov_json["farm"]["location"] == "Mandya, Karnataka"
    assert len(ov_json["market_summary"]["prices"]) == 12

    # 2. ESP32 Sensor Ingestion rejects bad token & zero-frame
    bad_auth = client.post(
        "/api/sensors/ingest",
        json={
            "farm_id": "farm-mandya-01",
            "soil_moisture": 31.0,
            "temperature": 37.5,
            "humidity": 48.0,
            "soil_ph": 5.0,
            "source": "esp32",
        },
        headers={"X-Device-Token": "wrong"},
    )
    assert bad_auth.status_code == 401

    bad_zero = client.post(
        "/api/sensors/ingest",
        json={
            "farm_id": "farm-mandya-01",
            "soil_moisture": 0.0,
            "temperature": 0.0,
            "humidity": 0.0,
            "soil_ph": 0.0,
            "source": "esp32",
        },
        headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
    )
    assert bad_zero.status_code == 422

    # 3. Valid stressed ESP32 frame triggers alerts (low_moisture, high_temperature, unsuitable_ph, irrigation_required)
    ingest = client.post(
        "/api/sensors/ingest",
        json={
            "farm_id": "farm-mandya-01",
            "device_id": "esp32-gg-01",
            "soil_moisture": 29.0,
            "temperature": 37.2,
            "humidity": 48.0,
            "soil_ph": 5.1,
            "light_intensity": 45000.0,
            "source": "esp32",
        },
        headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
    )
    assert ingest.status_code == 201, ingest.text
    alert_types = {a["alert_type"] for a in ingest.json()["alerts_triggered"]}
    assert "low_moisture" in alert_types
    assert "high_temperature" in alert_types
    assert "unsuitable_ph" in alert_types

    # 4. Smart Water Pump Control: Manual Mode must NOT be overridden by Auto, Safety code enforced
    # Switch back to simulation mode so manual/auto simulation behavior is tested cleanly
    client.post("/api/sensors/simulation-mode?enabled=true&farm_id=farm-mandya-01")

    # Block start without authorization code
    blocked = client.post(
        "/api/pump/command?farm_id=farm-mandya-01",
        json={"action": "on", "user_authorized": True, "safety_code": "INVALID"},
    )
    assert blocked.status_code == 403

    # Manual start with explicit authorization
    manual_on = client.post(
        "/api/pump/command?farm_id=farm-mandya-01",
        json={"action": "on", "user_authorized": True, "safety_code": settings.PUMP_SAFETY_CODE},
    )
    assert manual_on.status_code == 200
    assert manual_on.json()["pump"]["mode"] == "manual"
    assert manual_on.json()["pump"]["pump_on"] is True

    # Even if moisture is high (> target), Auto mode MUST NOT turn off Manual pump
    client.post(
        "/api/sensors/ingest",
        json={
            "farm_id": "farm-mandya-01",
            "soil_moisture": 72.0,
            "temperature": 26.0,
            "humidity": 68.0,
            "soil_ph": 6.5,
            "source": "simulation",
        },
        headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
    )
    after_high_moist = client.get("/api/pump/status?farm_id=farm-mandya-01")
    assert after_high_moist.json()["pump"]["pump_on"] is True
    assert after_high_moist.json()["pump"]["mode"] == "manual"

    # Emergency STOP immediately turns OFF pump and blocks restart until reset
    estop = client.post(
        "/api/pump/command?farm_id=farm-mandya-01",
        json={"action": "emergency_stop"},
    )
    assert estop.status_code == 200
    assert estop.json()["pump"]["pump_on"] is False
    assert estop.json()["pump"]["emergency_stop"] is True

    locked = client.post(
        "/api/pump/command?farm_id=farm-mandya-01",
        json={"action": "on", "user_authorized": True, "safety_code": settings.PUMP_SAFETY_CODE},
    )
    assert locked.status_code == 403

    # Reset emergency & switch to Auto -> low moisture turns pump ON automatically in sim mode
    client.post("/api/pump/command?farm_id=farm-mandya-01", json={"action": "reset_emergency"})
    client.post(
        "/api/sensors/ingest",
        json={
            "farm_id": "farm-mandya-01",
            "soil_moisture": 26.0,
            "temperature": 27.0,
            "humidity": 65.0,
            "soil_ph": 6.5,
            "source": "simulation",
        },
        headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
    )
    auto_switch = client.post("/api/pump/mode?farm_id=farm-mandya-01", json={"mode": "auto"})
    assert auto_switch.status_code == 200
    assert auto_switch.json()["pump"]["mode"] == "auto"
    assert auto_switch.json()["pump"]["pump_on"] is True

    # 5. Live / Cached Vegetable Market Prices & Analytics & Predictions
    mkt = client.get("/api/market/prices?state=Karnataka&market=Mandya")
    assert mkt.status_code == 200
    assert mkt.json()["is_live"] is False  # No API key set -> honest fallback
    assert len(mkt.json()["prices"]) == 12

    analytics = client.get("/api/market/analytics?vegetable=Tomato&market=Mandya&period=weekly")
    assert analytics.status_code == 200
    assert analytics.json()["highest_priced"] is not None

    pred = client.get("/api/market/predictions?vegetable=Tomato&market=Mandya")
    assert pred.status_code == 200
    assert len(pred.json()["horizons"]) == 3

    # 6. Agentic AI Crop Selection (12-point combined soil + water + market profit output)
    rec = client.post(
        "/api/crops/recommend",
        json={
            "farm_id": "farm-mandya-01",
            "location": "Mandya, Karnataka",
            "soil_ph": 6.5,
            "temperature": 28.0,
            "humidity": 65.0,
            "water_availability": "Medium",
            "area_hectares": 2.0,
            "preferred_market": "Mandya",
        },
    )
    assert rec.status_code == 200, rec.text
    best = rec.json()["best_vegetable"]
    assert best["agricultural_suitability_score"] > 50.0
    assert best["estimated_profit_inr"] > 0.0
    assert len(rec.json()["alternatives"]) == 3

    # 7. AI Agricultural Assistant (Ollama / Structured Tool Fallback)
    chat = client.post(
        "/api/assistant/chat",
        json={"farm_id": "farm-mandya-01", "message": "Which vegetable should I grow and what is today's tomato price?"},
    )
    assert chat.status_code == 200
    assert len(chat.json()["tools_invoked"]) >= 2
    assert "Tomato" in chat.json()["reply"] or "Mandya" in chat.json()["reply"]

    # 8. Resource Optimization & CSV Reports
    res_opt = client.get("/api/resources/optimization?farm_id=farm-mandya-01")
    assert res_opt.status_code == 200
    assert res_opt.json()["irrigation_frequency"] >= 1

    csv_dl = client.get("/api/resources/export-csv?farm_id=farm-mandya-01")
    assert csv_dl.status_code == 200
    assert "soil_moisture_pct" in csv_dl.text
