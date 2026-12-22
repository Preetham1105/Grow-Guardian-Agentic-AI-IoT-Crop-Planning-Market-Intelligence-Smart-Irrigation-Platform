# Grow Guardian — Agentic AI-Based IoT System for Sustainable Crop Planning and Resource Optimization

**Grow Guardian** is a full-stack smart agriculture platform built with **React 19 + Vite + TypeScript + Tailwind CSS + Recharts**, **Python FastAPI**, **Firebase Realtime Database & Firebase Authentication**, **Scikit-learn ML (Crop Suitability & Vegetable Price Forecasting)**, **Agmarknet (`data.gov.in`) Karnataka Market Intelligence**, **Ollama Tool-Calling Agentic AI**, and **ESP32 IoT Sensors & Safety-Gated Water Pump Control**.

---

## Architecture & Folder Structure

```
grow-guardian/
├── .env.example                                  # Firebase, Agmarknet (data.gov.in), Ollama, ESP32 config
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── pytest.ini
│   ├── scripts/
│   │   ├── seed_firebase_data.py                 # Seeds initial Firebase RTDB structures & historical market data
│   │   └── sample_esp32_payload.json             # Sample ESP32 sensor JSON payload
│   ├── tests/
│   │   ├── test_ml_and_price_models.py           # Tests crop ML suitability + Scikit-learn price prediction
│   │   └── test_grow_guardian_api.py             # End-to-end API, pump safety, market, alerts & agent tests
│   └── app/
│       ├── main.py                               # FastAPI entrypoint, background IoT simulator & pump runtime guard
│       ├── core/
│       │   ├── config.py                         # Settings loaded from .env
│       │   └── firebase_client.py                # Firebase RTDB REST client + local isolated test backend
│       ├── schemas/
│       │   └── models.py                         # Pydantic schemas for all 12 database collections & endpoints
│       ├── data/
│       │   ├── crop_catalog.py                   # Agronomic profiles, costs, yields & durations for 12 vegetables
│       │   └── karnataka_mandi_reference.py      # Verified Karnataka APMC historical mandi reference dataset (explicitly dated fallback)
│       ├── ml/
│       │   ├── data/vegetable_crop_dataset.csv   # 2,400-row 12-vegetable agricultural dataset
│       │   ├── train_crop_model.py               # Trains RandomForestClassifier for 12 vegetables
│       │   ├── crop_recommender.py               # Agronomic suitability inference
│       │   └── price_predictor.py                # Pandas/NumPy/Scikit-learn 7/15/30-day vegetable price predictor
│       ├── services/
│       │   ├── iot_service.py                    # ESP32 telemetry ingestion, validation, heartbeat & simulation mode
│       │   ├── pump_service.py                   # Automatic & Manual pump controller with runtime/safety/disconnect guards
│       │   ├── market_service.py                 # Live data.gov.in Agmarknet fetcher + Karnataka filters + honest fallback
│       │   ├── alert_service.py                  # Threshold, disconnection, pump runtime, price change & crop alerts
│       │   ├── resource_service.py               # Water usage, pump hours, NPK fertilizer & wastage optimization
│       │   ├── crop_agent_service.py             # Joint Agricultural + Market profitability planner (12-point output)
│       │   ├── ollama_agent_service.py           # Ollama /api/chat tool-calling assistant & structured tool executor
│       │   └── seed_service.py                   # Populates Firebase RTDB schemas if empty
│       └── api/
│           └── routes/
│               ├── dashboard.py                  # Unified dashboard overview & settings
│               ├── sensors.py                    # ESP32 ingest, live readings, history, simulator
│               ├── pump.py                       # Auto/Manual mode, ON/OFF, Emergency STOP, safety authorization
│               ├── market.py                     # Live prices, historical analytics, 7/15/30-day ML predictions
│               ├── crops.py                      # Agentic crop selection combining soil + water + market profit
│               ├── assistant.py                  # Ollama conversational assistant + decision logs
│               ├── resources.py                  # Water/fertilizer optimization & CSV reports
│               └── alerts.py                     # Alerts listing, threshold evaluation & acknowledgement
├── iot/
│   └── esp32_grow_guardian/
│       └── esp32_grow_guardian.ino               # ESP32 firmware: Soil Moisture, DHT22, Soil pH, Light, Relay + Safety Pin
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── lib/
        │   ├── firebase.ts                       # Firebase Auth + Firebase RTDB live listener hooks
        │   └── api.ts                            # FastAPI REST client
        ├── types/growGuardian.ts
        ├── components/
        │   ├── Layout.tsx                        # Responsive 12-page agriculture sidebar
        │   └── SafetyConfirmModal.tsx            # Explicit operator pump authorization dialog
        └── pages/
            ├── AuthPage.tsx                      # 1. Login / Registration (Firebase Auth)
            ├── DashboardPage.tsx                 # 2. Main Dashboard
            ├── SensorMonitoringPage.tsx          # 3. Live Sensor Monitoring
            ├── PumpControlPage.tsx               # 4. Smart Irrigation & Water Pump Control
            ├── MarketPricesPage.tsx              # 5. Live Vegetable Market Prices (Karnataka)
            ├── PriceAnalyticsPage.tsx            # 6. Price Analytics & Interactive Graphs
            ├── CropRecommendationPage.tsx        # 7. AI Crop Recommendation (Agri + Market Profit)
            ├── AssistantPage.tsx                 # 8. AI Agricultural Assistant (Ollama + Tools)
            ├── ResourceOptimizationPage.tsx      # 9. Resource Optimization
            ├── AlertsPage.tsx                    # 10. Alerts & Notifications
            ├── ReportsPage.tsx                   # 11. Reports & Exports
            └── SettingsPage.tsx                  # 12. Settings
```

---

## Step-by-Step Setup & Execution

### 1. Environment Variables
Copy `.env.example` to `.env` inside `grow-guardian/`:
```powershell
Copy-Item .env.example .env
```
- **Firebase:** Pre-filled with your `smart-polyhouse-dc97b` Firebase Realtime Database and Auth settings (change to your own project if desired).
- **Agmarknet Live Prices (`DATA_GOV_API_KEY`):** Register for a free API key on [data.gov.in](https://data.gov.in/) and set `DATA_GOV_API_KEY`. When omitted or unreachable, Grow Guardian clearly displays the last cached / dated reference snapshot (`is_live: false`) and never generates fake live prices.
- **Ollama Local LLM:** Install [Ollama](https://ollama.com/), run `ollama pull llama3.2`, and run `ollama serve`.

### 2. Backend Setup (Python 3.11 + FastAPI + Scikit-learn)
```powershell
cd grow-guardian/backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Train the 12-vegetable Scikit-learn suitability model
python -m app.ml.train_crop_model

# Seed Firebase Realtime Database (optional — also runs safely on API startup)
python scripts/seed_firebase_data.py

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

### 3. Frontend Setup (React 19 + Vite + TypeScript)
```powershell
cd grow-guardian/frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 4. Automated Testing
```powershell
cd grow-guardian/backend
.\.venv\Scripts\Activate.ps1
pytest -v
```
