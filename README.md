# Grow Guardian — Agentic AI IoT Crop Planning, Market Intelligence & Smart Irrigation Platform

Grow Guardian helps farmers decide **which vegetable to grow** based on live soil/climate telemetry, tank water availability, Karnataka APMC wholesale market prices (`https://api.dharun.dev`), Scikit-learn suitability & trend modeling, and Ollama tool-calling Agentic AI.

---

## Architecture & Workspace Layout

### Backend (`backend/`)
- `storage.py` — Unified SQLite persistence (`agri_data.db`) + optional Firebase Realtime Database REST sync (`FIREBASE_DB_URL`).
- `sensor_service.py` — Soil Moisture, DHT22 Temperature & Humidity, Soil pH, tank Water Availability, and ESP32 connectivity (`actual_hardware` vs `simulated` clearly tagged).
- `irrigation_service.py` — Automatic crop-threshold control, Manual override priority, **Emergency STOP** latch, max safety runtime cap, and Hardware Authorization gate.
- `mandi_service.py` — Real Karnataka APMC vegetable market integration (`https://api.dharun.dev/v1/mandi/commodities` & `/v1/mandi`), quintal-to-kg conversion (`price_per_kg = modal_price / 100`), caching, and snapshot persistence (`reporting_date` separated from `retrieved_at`).
- `price_analysis.py` — Pandas/NumPy historical comparison & guarded Scikit-learn `LinearRegression` trend projections (`>= 4` verified dates required).
- `crop_recommendation.py` — Scikit-learn RandomForest + biophysical suitability scoring first, combined with live Mandi profitability calculation.
- `agent_service.py` — Ollama structured tool-calling agent (`get_farm_sensors`, `get_karnataka_commodities`, `get_vegetable_prices`, `recommend_crops`, `get_irrigation_plan`) with OpenAI / deterministic tool-grounded fallbacks.
- `simulate_esp32.py` — Virtual ESP32 sensor simulator (`is_simulated: True`).
- `main.py` — FastAPI server mounting all `/api/*` routes and serving `frontend/dist/`.

### Frontend (`frontend/`)
- React 19 + Vite + **TypeScript** (`src/`) + Tailwind CSS + Recharts + Lucide React.
- 11-page dark forest-green (`#0C3325`) & off-white (`#F7F8F5`) SaaS interface (`Dashboard`, `Live Sensor Monitoring`, `Smart Irrigation`, `Vegetable Market Prices`, `Market Price Analytics`, `AI Crop Advisor`, `Agricultural AI Assistant`, `Resource Optimization`, `Alerts`, `Reports`, `Settings`).

---

## Complete Setup & Run Instructions

### 1. Backend Python Environment
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
copy backend\.env.example backend\.env
```
Optional `.env` settings:
- Set `OLLAMA_BASE_URL=http://127.0.0.1:11434` and `OLLAMA_MODEL=llama3.2` after installing/running Ollama locally (`ollama pull llama3.2`).
- Set `FIREBASE_DB_URL=https://your-project-default-rtdb.firebaseio.com` (and optional `FIREBASE_AUTH_TOKEN`) to mirror telemetry, alerts, irrigation status, and market snapshots live to Firebase Realtime Database.

### 2. Build Frontend TypeScript Bundle
```powershell
cd frontend
npm install
npm run build
cd ..
```

### 3. Start FastAPI Server
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
```
Open **http://127.0.0.1:8000** in your browser. (For frontend hot-reload during development, run `npm run dev` in `frontend/` and open `http://localhost:5173`.)

### 4. Start Virtual ESP32 Simulator (Optional Demo)
```powershell
.\.venv\Scripts\python.exe backend/simulate_esp32.py
```

### 5. Run Automated Tests
```powershell
.\.venv\Scripts\python.exe -m pytest backend/test_system.py -v
```
