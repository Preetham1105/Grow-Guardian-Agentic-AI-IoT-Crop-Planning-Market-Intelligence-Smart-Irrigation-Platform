import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app


def _make_test_client():
    tmp_dir = tempfile.mkdtemp()
    db_file = Path(tmp_dir) / "test_agri.db"
    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    return client, test_engine


def test_full_backend_workflow():
    client, _engine = _make_test_client()
    try:
        # 1. Health check
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        # 2. Register user (auto-provisions starter farm + reading)
        reg = client.post(
            "/api/auth/register",
            json={
                "full_name": "Priya Nair",
                "email": "priya@farmtest.io",
                "password": "StrongPassword123",
                "role": "farmer",
            },
        )
        assert reg.status_code == 201, reg.text
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Fetch farm
        farms = client.get("/api/farms", headers=headers)
        assert farms.status_code == 200
        farm_id = farms.json()[0]["id"]

        # 4. ESP32 Sensor Ingestion: invalid device token rejected
        bad_token = client.post(
            "/api/sensors/ingest",
            json={
                "farm_id": farm_id,
                "device_id": "esp32-node-01",
                "soil_moisture": 24.0,
                "temperature": 37.2,
                "humidity": 42.0,
                "soil_ph": 5.1,
                "light_intensity": 42000.0,
                "source": "esp32",
            },
            headers={"X-Device-Token": "wrong-token"},
        )
        assert bad_token.status_code == 401

        # 5. ESP32 Sensor Ingestion: valid stressed reading generates alerts
        good_ingest = client.post(
            "/api/sensors/ingest",
            json={
                "farm_id": farm_id,
                "device_id": "esp32-node-01",
                "soil_moisture": 24.0,
                "temperature": 37.2,
                "humidity": 42.0,
                "soil_ph": 5.1,
                "light_intensity": 42000.0,
                "nitrogen": 30.0,
                "phosphorus": 20.0,
                "potassium": 18.0,
                "rainfall_mm": 110.0,
                "source": "esp32",
            },
            headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
        )
        assert good_ingest.status_code == 201, good_ingest.text
        assert good_ingest.json()["data_type"] == "measured"

        # 6. Verify alerts created (low_moisture, high_temperature, unsuitable_ph, irrigation_required, critical_condition)
        alerts_resp = client.get(f"/api/alerts/{farm_id}", headers=headers)
        assert alerts_resp.status_code == 200
        alert_types = {a["alert_type"] for a in alerts_resp.json()}
        assert "low_moisture" in alert_types
        assert "high_temperature" in alert_types
        assert "unsuitable_ph" in alert_types

        # Acknowledge first alert
        first_alert_id = alerts_resp.json()[0]["id"]
        ack = client.post(f"/api/alerts/{first_alert_id}/acknowledge", headers=headers)
        assert ack.status_code == 200
        assert ack.json()["is_acknowledged"] is True

        # 7. IoT Simulation tick
        sim = client.post(f"/api/sensors/{farm_id}/simulate-tick", headers=headers)
        assert sim.status_code == 201
        assert sim.json()["data_type"] == "simulated"

        # 8. ML Crop Recommendation endpoint
        crop_rec = client.post(
            "/api/crops/recommend",
            json={
                "farm_id": farm_id,
                "nitrogen": 85,
                "phosphorus": 48,
                "potassium": 40,
                "temperature": 24.0,
                "humidity": 82.0,
                "soil_ph": 6.4,
                "rainfall": 220.0,
            },
            headers=headers,
        )
        assert crop_rec.status_code == 201
        assert crop_rec.json()["recommended_crop"] == "rice"

        # 9. Smart Irrigation Safety Interlock MUST block unauthorized start
        blocked = client.post(
            f"/api/irrigation/{farm_id}/authorize",
            json={
                "action": "start",
                "duration_minutes": 15,
                "user_authorized": True,
                "safety_code": settings.PUMP_SAFETY_CODE,
            },
            headers=headers,
        )
        assert blocked.status_code == 403

        # Arm safety interlock, then start with wrong code -> still blocked
        arm = client.post(f"/api/irrigation/{farm_id}/safety-arm", json={"armed": True}, headers=headers)
        assert arm.status_code == 200 and arm.json()["pump_safety_armed"] is True

        wrong_code = client.post(
            f"/api/irrigation/{farm_id}/authorize",
            json={
                "action": "start",
                "duration_minutes": 10,
                "user_authorized": True,
                "safety_code": "WRONG",
            },
            headers=headers,
        )
        assert wrong_code.status_code == 403

        # Valid authorization starts simulated pump
        started = client.post(
            f"/api/irrigation/{farm_id}/authorize",
            json={
                "action": "start",
                "duration_minutes": 10,
                "user_authorized": True,
                "safety_code": settings.PUMP_SAFETY_CODE,
            },
            headers=headers,
        )
        assert started.status_code == 200
        assert started.json()["pump_status"] == "running"
        assert started.json()["safety_verified"] is True

        # ESP32 device-command polling confirms armed + authorized
        dev_cmd = client.get(
            f"/api/irrigation/{farm_id}/device-command",
            headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
        )
        assert dev_cmd.status_code == 200
        assert dev_cmd.json()["pump_authorized"] is True

        # Stop pump
        stopped = client.post(
            f"/api/irrigation/{farm_id}/authorize",
            json={"action": "stop"},
            headers=headers,
        )
        assert stopped.status_code == 200
        assert stopped.json()["pump_status"] == "completed"

        # 10. Fertilizer analysis & resource report
        fert = client.post(f"/api/fertilizer/{farm_id}/analyze", headers=headers)
        assert fert.status_code == 200
        assert "recommendations" in fert.json()

        rep = client.get(f"/api/reports/{farm_id}/summary", headers=headers)
        assert rep.status_code == 200
        assert rep.json()["resource_report"]["total_irrigation_events"] >= 1

        # 11. Weather endpoint (graceful fallback when offline in sandbox)
        weather = client.get(f"/api/weather/{farm_id}", headers=headers)
        assert weather.status_code == 200
        assert len(weather.json()["forecast"]) == 5

        # 12. Agentic AI evaluation & Chatbot
        agent_eval = client.post(f"/api/agent/{farm_id}/evaluate", headers=headers)
        assert agent_eval.status_code == 200, agent_eval.text
        assert len(agent_eval.json()["tools_invoked"]) >= 6

        chat = client.post(
            "/api/agent/chat",
            json={"farm_id": farm_id, "message": "When should I irrigate and which crop fits?"},
            headers=headers,
        )
        assert chat.status_code == 200
        assert len(chat.json()["reply"]) > 20
        assert len(chat.json()["tools_invoked"]) >= 1

        # 13. Agent status, CSV report export, Farm settings PATCH, and invalid sensor validation
        agent_status = client.get("/api/agent/status", headers=headers)
        assert agent_status.status_code == 200
        assert "ollama_online" in agent_status.json()

        csv_resp = client.get(f"/api/reports/{farm_id}/export-csv", headers=headers)
        assert csv_resp.status_code == 200
        assert "soil_moisture_pct" in csv_resp.text

        patch_resp = client.patch(
            f"/api/farms/{farm_id}",
            json={"current_crop": "maize", "moisture_min_threshold": 40.0},
            headers=headers,
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["current_crop"] == "maize"

        bad_sensor = client.post(
            "/api/sensors/ingest",
            json={
                "farm_id": farm_id,
                "device_id": "esp32-node-01",
                "soil_moisture": 0.0,
                "temperature": 0.0,
                "humidity": 0.0,
                "soil_ph": 0.0,
                "light_intensity": 100.0,
                "source": "esp32",
            },
            headers={"X-Device-Token": settings.ESP32_DEVICE_TOKEN},
        )
        assert bad_sensor.status_code == 422
    finally:
        app.dependency_overrides.clear()
