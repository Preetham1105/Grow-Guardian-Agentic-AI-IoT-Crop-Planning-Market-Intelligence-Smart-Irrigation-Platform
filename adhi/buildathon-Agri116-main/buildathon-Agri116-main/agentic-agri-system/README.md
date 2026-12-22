# Agentic AI-Based IoT System for Sustainable Crop Planning and Resource Optimization

A complete full-stack smart agriculture platform combining **ESP32 IoT telemetry & simulation**, **PostgreSQL persistence**, **Scikit-learn Crop Recommendation**, **Ollama tool-calling Agentic AI**, **Safety-Gated Smart Irrigation**, **Fertilizer & Resource Optimization**, **Live Weather Integration**, and an **11-Page React + Vite + Tailwind CSS Dashboard**.

---

## Architecture Overview

```
┌───────────────────────────────────────────────────────────────────────────┐
│                React + Vite + Tailwind CSS + Recharts UI                  │
│  11 Pages: Auth · Dashboard · Sensors · Crop ML · Agent Chat · Irrigation │
│            Fertilizer · Weather · Alerts · Reports · Settings             │
└──────────────────────────────────┬────────────────────────────────────────┘
                                   │ REST API (JWT Auth + JSON)
┌──────────────────────────────────▼────────────────────────────────────────┐
│                       FastAPI Backend (Python)                            │
│  ┌─────────────┐ ┌─────────────┐ ┌──────────────┐ ┌────────────────────┐  │
│  │ IoT & Sim   │ │ Crop ML     │ │ Agentic AI   │ │ Irrigation &       │  │
│  │ Engine      │ │ RandomForest│ │ (Ollama +    │ │ Fertilizer Engine  │  │
│  │ (ESP32 API) │ │ Classifier  │ │  Tool Calls) │ │ (Safety Interlock) │  │
│  └──────┬──────┘ └──────┬──────┘ └──────┬───────┘ └─────────┬──────────┘  │
└─────────┼───────────────┼───────────────┼───────────────────┼─────────────┘
          │               │               │                   │
          ▼               ▼               ▼                   ▼
   ┌─────────────┐ ┌──────────────┐ ┌──────────────┐   ┌───────────────┐
   │ ESP32 Node  │ │ PostgreSQL   │ │ Ollama Local │   │ Open-Meteo /  │
   │ (or Sim)    │ │ (8 Core      │ │ LLM Server   │   │ OpenWeather   │
   │ DHT22/Soil/ │ │  Tables)     │ │ (Structured  │   │ Weather API   │
   │ pH/LDR/Pump │ │              │ │  Tools)      │   │ (+ Fallback)  │
   └─────────────┘ └──────────────┘ └──────────────┘   └───────────────┘
```

---

## Project Folder Structure

```
agentic-agri-system/
├── .env.example
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── scripts/
│   │   └── seed_sample_data.py
│   ├── tests/
│   │   ├── test_api_end_to_end.py
│   │   └── test_ml_model.py
│   └── app/
│       ├── main.py
│       ├── core/
│       │   ├── config.py
│       │   ├── database.py
│       │   └── security.py
│       ├── models/
│       │   ├── __init__.py
│       │   └── entities.py
│       ├── schemas/
│       │   ├── auth.py
│       │   ├── farm.py
│       │   ├── iot.py
│       │   ├── crop.py
│       │   ├── irrigation.py
│       │   ├── fertilizer.py
│       │   ├── weather.py
│       │   ├── alert.py
│       │   └── agent.py
│       ├── ml/
│       │   ├── data/crop_dataset.csv
│       │   ├── artifacts/
│       │   ├── train_crop_model.py
│       │   └── crop_predictor.py
│       ├── services/
│       │   ├── seed_service.py
│       │   ├── iot_service.py
│       │   ├── alert_service.py
│       │   ├── irrigation_service.py
│       │   ├── fertilizer_service.py
│       │   ├── weather_service.py
│       │   ├── agent_tools.py
│       │   └── agent_service.py
│       └── api/
│           ├── deps.py
│           └── routes/
│               ├── auth.py
│               ├── farms.py
│               ├── sensors.py
│               ├── crops.py
│               ├── irrigation.py
│               ├── fertilizer.py
│               ├── weather.py
│               ├── alerts.py
│               ├── agent.py
│               └── reports.py
├── iot/
│   └── esp32_agri_node/
│       └── esp32_agri_node.ino
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── index.html
    └── src/
        ├── App.tsx
        ├── index.css
        ├── lib/api.ts
        ├── types/agri.ts
        ├── components/
        │   ├── Layout.tsx
        │   ├── StatCard.tsx
        │   └── SafetyPumpModal.tsx
        └── pages/
            ├── AuthPage.tsx
            ├── DashboardPage.tsx
            ├── SensorMonitoringPage.tsx
            ├── CropRecommendationPage.tsx
            ├── AgenticAssistantPage.tsx
            ├── SmartIrrigationPage.tsx
            ├── FertilizerManagementPage.tsx
            ├── WeatherMonitoringPage.tsx
            ├── AlertsPage.tsx
            ├── ReportsAnalyticsPage.tsx
            └── SettingsPage.tsx
```

---

## Step-by-Step Installation & Setup

### 1. Database Setup (PostgreSQL)
Create a PostgreSQL database named `agentic_agri`:

```sql
CREATE DATABASE agentic_agri;
```

Copy `.env.example` to `.env` inside `agentic-agri-system/` and update `DATABASE_URL` with your PostgreSQL username and password:

```env
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/agentic_agri
```

### 2. Backend Setup (Python 3.11 + FastAPI + Scikit-learn)

```powershell
cd agentic-agri-system/backend

# Create virtual environment using Python 3.11
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install Python dependencies
pip install -r requirements.txt

# Train the Scikit-learn Crop Recommendation ML model
python -m app.ml.train_crop_model

# (Optional) Seed sample farm, sensor readings, irrigation history & alerts
python scripts/seed_sample_data.py

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

API interactive docs will be available at `http://localhost:8000/docs`.

### 3. Local LLM Setup (Ollama)
Install [Ollama](https://ollama.com/), start the Ollama service, and pull a tool-capable local model:

```powershell
ollama pull llama3.2
ollama serve
```

Configure `OLLAMA_BASE_URL` (default `http://localhost:11434`) and `OLLAMA_MODEL` (default `llama3.2`) in `.env`.
When Ollama is offline, the system clearly reports `ollama_connected: false` while still executing its structured diagnostic tools deterministically without fabricating LLM prose.

### 4. Frontend Setup (React + Vite + Tailwind CSS)

```powershell
cd agentic-agri-system/frontend

# Install Node packages
npm install

# Start Vite development server
npm run dev
```

Open `http://localhost:5173`.

### 5. Running Automated Tests

```powershell
cd agentic-agri-system/backend
.\.venv\Scripts\Activate.ps1
pytest -v
```

### 6. ESP32 Hardware Setup (Optional)
Open `iot/esp32_agri_node/esp32_agri_node.ino` in Arduino IDE:
- Install `DHT sensor library`, `ArduinoJson`, and ESP32 board support.
- Update `WIFI_SSID`, `WIFI_PASSWORD`, `API_BASE_URL`, `FARM_ID`, and `ESP32_DEVICE_TOKEN`.
- For pump safety, the firmware enforces **both** a physical safety-enable switch pin (`SAFETY_INTERLOCK_PIN`) and explicit backend authorization (`pump_authorized == true`) before driving the relay.

---

## Safety & Data Integrity Guarantees
- **Pump Safety Interlock:** Neither the AI agent nor single-click controls can actuate the physical pump without `safety_armed = true`, `user_authorized = true`, and a valid safety confirmation code (`CONFIRM-IRRIGATE`).
- **Measured vs. Estimated Transparency:** Live ESP32/simulated sensor telemetry is tagged `Measured`, while agronomic water/fertilizer calculations and ML inferences are tagged `Estimated`.
- **Real ML Model:** Predictions come strictly from a trained `RandomForestClassifier` fitted on `backend/app/ml/data/crop_dataset.csv`.
