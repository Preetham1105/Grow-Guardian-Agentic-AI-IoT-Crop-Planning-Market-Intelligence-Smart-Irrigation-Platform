# Firebase Integration — Grow Guardian (`smart-polyhouse-dc97b`)

## Realtime Database URL
`https://smart-polyhouse-dc97b-default-rtdb.asia-southeast1.firebasedatabase.app`

## Database Structure

```
smart-polyhouse-dc97b (root)
├── farm/                     ← Farm profile, location, Karnataka market & crop thresholds
├── sensors/                  ← Latest Soil Moisture, DHT22 Temp/Humidity, Soil pH, source & dataType
├── sensor_history/           ← Time-series sensor readings (actual ESP32 vs simulated)
├── controls/                 ← Water pump mode ("Auto" | "Manual"), pumpOn, emergencyStop, safetyAuthorized
├── irrigation_history/       ← Pump run history, duration, estimated water liters
├── crop_information/         ← Agronomic bounds, water requirements & baseline cultivation costs
├── crop_recommendations/     ← ML + Agentic AI Crop Advisor decisions
├── market_cache/             ← Cached Agmarknet (api.dharun.dev) snapshots with retrieval timestamp & date
├── ai_decisions/             ← Structured Ollama tool-calling logs
└── alerts/                   ← Moisture, temperature, pH, pump runtime, disconnect & market alerts
```
