# Hardware Circuit & Firmware Guide — Agentic AI Crop & Resource Optimizer (`ESP32_MANDYA_01`)

Complete hardware schematic, pin mapping, safety guidelines, and production-ready Arduino/C++ firmware wired directly to the FastAPI backend (`POST /api/sensor-data`).

---

## 1. Bill of Materials (BOM)

| # | Component | Specification / Notes | Qty |
|---|---|---|---|
| 1 | **ESP32 DevKit V1** | 30-pin or 38-pin dual-core Wi-Fi + BLE microcontroller (3.3V logic) | 1 |
| 2 | **Capacitive Soil Moisture Sensor** | v1.2 or v2.0 (corrosion-resistant analog probe; works at 3.3V) | 1 |
| 3 | **DHT22 (AM2302) Sensor** | Digital Temperature (`-40..80°C`) & Humidity (`0..100% RH`) | 1 |
| 4 | **10 kΩ Pull-Up Resistor** | Required between DHT22 `DATA` and `3.3V` if using a bare 4-pin DHT22 | 1 |
| 5 | **Analog Soil pH Sensor Module** | BNC glass electrode probe + signal amplifier board (`PO` analog output) | 1 |
| 6 | **Light Intensity Sensor (LDR)** | 3-pin analog LDR module (`AO`) or GL5528 LDR + `10 kΩ` resistor divider | 1 |
| 7 | **1-Channel 5V Relay Module** | Optocoupler-isolated (e.g., PC817) with `COM` / `NO` / `NC` terminals | 1 |
| 8 | **Mini DC Submersible Water Pump** | 5V–12V DC micro water pump + silicone irrigation tubing | 1 |
| 9 | **External Pump Power Supply** | Dedicated 5V 2A or 12V 2A DC adapter (isolated from ESP32 3.3V rail) | 1 |
| 10 | **1N4007 Flyback Diode** | Protects relay contacts & ESP32 from DC pump inductive back-EMF spikes | 1 |
| 11 | **Voltage Divider Resistors** *(optional)* | `10 kΩ` + `18 kΩ` (or `20 kΩ`) if pH board `PO` output exceeds `3.3V` | 1 pair |
| 12 | **Prototyping Accessories** | Breadboard / perfboard, jumper wires (M-F, M-M), common `GND` bus | 1 set |

---

## 2. Pin-to-Pin Wiring Table (Safe ADC1 + Digital GPIOs)

> **Why ADC1 only?** On the ESP32, **ADC2** pins (`GPIO 0, 2, 4, 12–15, 25–27`) share hardware with the Wi-Fi radio and fail when `WiFi.h` is active. All three analog sensors below are wired exclusively to **ADC1** (`GPIO 32, 34, 35`) so Wi-Fi and analog sampling run concurrently with zero conflicts.

| Component | Module Pin | ESP32 Pin | ESP32 Function | Notes |
|---|---|---|---|---|
| **Capacitive Soil Moisture** | `VCC` | `3.3V` | Power | Powers safely at 3.3V so `AO` stays `≤ 3.3V` |
| **Capacitive Soil Moisture** | `GND` | `GND` | Common Ground | Shared ground rail |
| **Capacitive Soil Moisture** | `AO` | **`GPIO 34`** | `ADC1_CH6` | Input-only ADC1 pin (ideal for analog sensors) |
| **Analog Soil pH Module** | `VCC` | `5V` (`VIN`) | Power | Most pH boards require 5V excitation |
| **Analog Soil pH Module** | `GND` | `GND` | Common Ground | Connect to ESP32 `GND` bus |
| **Analog Soil pH Module** | `PO` | **`GPIO 35`** | `ADC1_CH7` | Use `10 kΩ / 18 kΩ` voltage divider if `PO > 3.3V` |
| **Light Sensor (LDR)** | `VCC` | `3.3V` | Power | Powers LDR module / divider at 3.3V |
| **Light Sensor (LDR)** | `GND` | `GND` | Common Ground | Shared ground rail |
| **Light Sensor (LDR)** | `AO` | **`GPIO 32`** | `ADC1_CH4` | Analog irradiance voltage mapped to `lux` |
| **DHT22 Sensor** | `VCC` | `3.3V` | Power | Stable 3.3V logic |
| **DHT22 Sensor** | `GND` | `GND` | Common Ground | Shared ground rail |
| **DHT22 Sensor** | `DATA` | **`GPIO 4`** | Digital I/O | Add `10 kΩ` pull-up to `3.3V` if bare 4-pin sensor |
| **5V Relay Module** | `VCC` | `5V` (`VIN`) | Relay Power | Use external 5V + remove `JD-VCC` jumper for full isolation |
| **5V Relay Module** | `GND` | `GND` | Common Ground | Shared ground rail |
| **5V Relay Module** | `IN` | **`GPIO 26`** | Digital Output | Drives optocoupler trigger (`LOW` = ON for active-LOW relays) |

---

## 3. ASCII Wiring & Power Architecture Diagram

```text
                       +-------------------------------------+
                       |          ESP32 DevKit V1            |
                       |                                     |
  +----[3.3V Rail]-----+ 3V3                         VIN(5V) +----[5V Rail]----+
  |                    |                                     |                 |
  |  +---[10kΩ]--+     |                                     |                 |
  |  |           |     |                                     |                 |
  |  |  DHT22    +-----+ GPIO 4 (DATA)              GPIO 26  +---> Relay IN    |
  |  +--VCC  GND-+     |                                     |                 |
  |              |     |                                     |                 |
  +--Moisture VCC|     | GPIO 34 (ADC1_CH6) <---- Moisture AO|                 |
  |              |     |                                     |                 |
  +--LDR VCC     |     | GPIO 32 (ADC1_CH4) <--------- LDR AO|                 |
  |              |     |                                     |                 |
  |  pH Board PO +--+--+ GPIO 35 (ADC1_CH7)                  |   pH Board VCC -+
  |  (3.3V max*)    |  |                                     |   Relay VCC ----+
  |                 |  | GND                                 |
  |              [GND] +--+----------------------------------+
  |                       |
  +---(Optional Divider)--+   *If pH PO > 3.3V: PO --[10kΩ]--+-- GPIO 35
                                                             |
                                                          [18kΩ]
                                                             |
                                                            GND

  ======================= ISOLATED PUMP POWER CIRCUIT =======================

  External Pump Supply (+5V to +12V)
     (+) ----------------------------------------> Relay [COM]
                                                   Relay [NO] ---+
                                                                 |
                                    +---[ 1N4007 Diode ]<--+     |
                                    |    (Band/Cathode +)  |     |
                                    |                      v     v
                                    |                   +-----------+
                                    +---(Anode -)-------+  DC Pump  |
                                                        |  (+) (-)  |
                                                        +-----+-----+
     (-) -----------------------------------------------------+
```

---

## 4. Hardware Safety Notes

1. **Separate Pump & Relay Power Rails:** Never draw DC water pump current from the ESP32 `3.3V` pin. Use a dedicated `5V–12V` external supply wired through the relay's `COM` and `NO` (Normally Open) contacts. If your relay board has a `JD-VCC` jumper, remove it and feed `JD-VCC` from an external 5V supply while leaving `VCC` connected to logic reference for full optocoupler isolation.
2. **Flyback Diode Protection (`1N4007`):** Always place a `1N4007` diode in reverse-parallel across the DC pump terminals (white/silver cathode band toward pump `+`, anode toward pump `-`). Without it, switching off the inductive motor produces high-voltage spikes that weld relay contacts and reboot the ESP32.
3. **3.3V Analog Input Limit (`GPIO 32, 34, 35`):** ESP32 ADC pins are **not 5V tolerant** (absolute max `3.3V`–`3.6V`). Power the Capacitive Moisture Sensor and LDR divider from `3.3V`. If your Soil pH board (`5V` powered) outputs more than `3.3V` on `PO`, insert a `10 kΩ` / `18 kΩ` resistor divider (`Vgpio = Vpo × 18 / 28 ≈ 0.643 × Vpo`) and enable `PH_DIVIDER_RATIO` in firmware.
4. **Active-LOW vs. Active-HIGH Relay Logic:** Most 1-channel optocoupler relay boards are **Active-LOW** (`LOW` turns the pump ON, `HIGH` turns it OFF). Set `RELAY_ACTIVE_LOW = true` (default below) for Active-LOW modules, or `false` for Active-HIGH modules. The firmware writes the `OFF` state *before* configuring `pinMode(RELAY_PIN, OUTPUT)` to avoid an accidental pump pulse during boot.
5. **Common Ground Bus:** Connect ESP32 `GND`, Moisture `GND`, DHT22 `GND`, LDR `GND`, Soil pH `GND`, and Relay `GND` together on a clean ground rail so ADC measurements share a stable voltage reference.

---

## 5. FastAPI Backend Contract Reference

This firmware matches the exact endpoints and JSON schema in [backend/main.py](backend/main.py):

- **Endpoint:** `POST http://<BACKEND_HOST>:8000/api/sensor-data`
- **Request Payload (`SensorPayload`):**
  ```json
  {
    "device_id": "ESP32_MANDYA_01",
    "soil_moisture": 36.4,
    "temperature": 29.8,
    "humidity": 61.0,
    "light_percent": 53.3,
    "light_lux": 640.0,
    "soil_ph": 6.6,
    "pump_active": false
  }
  ```
- **Response (`SensorIngestionResponse`):**
  ```json
  {
    "status": "ok",
    "pump_command": true,
    "duration_sec": 330,
    "ai_summary": "Pump ON for 330s..."
  }
  ```

---

## 6. Complete ESP32 Firmware (`esp32_mandya_node.ino`)

### Required Arduino Libraries (Install via Arduino Library Manager)
1. **ArduinoJson** (v7.x by Benoit Blanchon)
2. **DHT sensor library** (by Adafruit) + **Adafruit Unified Sensor**
3. Built-in ESP32 Core libraries: `WiFi.h`, `HTTPClient.h`

```cpp
/*
 * AgriMind AI — ESP32 Hardware Node Firmware (ESP32_MANDYA_01)
 * Target Backend: FastAPI /api/sensor-data
 * Sensors (ADC1 + Digital): Moisture (GPIO 34), pH (GPIO 35), LDR (GPIO 32), DHT22 (GPIO 4)
 * Actuator: Optocoupler Relay Pump (GPIO 26)
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

// ============================================================================
// 1. WIFI & FASTAPI BACKEND CONFIGURATION
// ============================================================================
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";

// Replace with your PC's local IPv4 address running `uvicorn backend.main:app`
// Example: "http://192.168.1.42:8000/api/sensor-data"
const char* BACKEND_URL   = "http://192.168.1.100:8000/api/sensor-data";
const char* DEVICE_ID     = "ESP32_MANDYA_01";

// ============================================================================
// 2. PIN ASSIGNMENTS (SAFE ADC1 + DIGITAL GPIOS)
// ============================================================================
#define PIN_MOISTURE_AO  34   // ADC1_CH6 (Input-only)
#define PIN_PH_PO        35   // ADC1_CH7 (Input-only)
#define PIN_LDR_AO       32   // ADC1_CH4
#define PIN_DHT_DATA     4    // Digital GPIO (10k pull-up to 3.3V)
#define PIN_RELAY_IN     26   // Digital Output to 5V Relay IN

#define DHT_TYPE         DHT22

// Set true for standard Active-LOW optocoupler relays (LOW = ON, HIGH = OFF)
// Set false for Active-HIGH relays (HIGH = ON, LOW = OFF)
const bool RELAY_ACTIVE_LOW = true;

// ============================================================================
// 3. CALIBRATION CONSTANTS (MEASURE & TUNE FOR YOUR PROBES)
// ============================================================================
// Capacitive Soil Moisture raw ADC (0 - 4095):
// Measure in dry air (ADC_DRY_VALUE) and submerged in water (ADC_WET_VALUE)
const int   ADC_DRY_VALUE    = 3150;
const int   ADC_WET_VALUE    = 1350;

// Soil pH calibration (V_at_pH7 ~ 2.50V raw, or ~1.61V if 10k/18k divider used)
const float PH_DIVIDER_RATIO = 1.0f;    // Change to 1.555f if using 10k + 18k divider
const float PH_NEUTRAL_VOLT  = 2.50f;   // Voltage measured in pH 7.00 buffer
const float PH_SLOPE_V_PER_PH = -0.18f; // Typical analog pH board slope (~ -59mV * gain)

// Light Intensity (LDR) mapping: raw ADC 0..4095 -> 0..1200 lux
const bool  LDR_INVERTED     = false;   // Set true if higher light produces lower ADC
const float LDR_MAX_LUX      = 1200.0f;

// ============================================================================
// 4. TIMING & OFFLINE FAILSAFE THRESHOLDS
// ============================================================================
const unsigned long TELEMETRY_INTERVAL_MS   = 4000UL;   // Non-blocking 4-second poll
const unsigned long OFFLINE_TIMEOUT_MS      = 25000UL;  // Connection considered offline after 25s
const unsigned long MAX_OFFLINE_PUMP_MS     = 120000UL; // Max 2 min emergency offline pump run
const float         FAILSAFE_MAX_MOISTURE   = 65.0f;    // Never exceed 65% moisture
const float         FAILSAFE_CRITICAL_DRY   = 20.0f;    // Offline survival watering threshold

// ============================================================================
// 5. GLOBAL OBJECTS & STATE
// ============================================================================
DHT dht(PIN_DHT_DATA, DHT_TYPE);

unsigned long lastTelemetryMs     = 0;
unsigned long lastWiFiRetryMs     = 0;
unsigned long lastBackendOkMs     = 0;
unsigned long pumpStartMs         = 0;
unsigned long offlineWindowMs     = 0;
unsigned long targetDurationMs    = 0;
bool          pumpActive          = false;

// Cache last valid DHT22 values in case of occasional sensor checksum skip
float lastValidTemp     = 28.0f;
float lastValidHumidity = 60.0f;

// ============================================================================
// 6. RELAY & SENSOR HELPERS
// ============================================================================
void setPumpRelay(bool turnOn, unsigned long durationSec = 0) {
  if (turnOn) {
    if (!pumpActive) {
      offlineWindowMs = millis();
    }
    // Reset local countdown window to match remaining seconds returned by backend
    pumpStartMs = millis();
    targetDurationMs = durationSec * 1000UL;
  } else {
    targetDurationMs = 0UL;
  }
  pumpActive = turnOn;

  int pinLevel = RELAY_ACTIVE_LOW ? (turnOn ? LOW : HIGH) : (turnOn ? HIGH : LOW);
  digitalWrite(PIN_RELAY_IN, pinLevel);
}

int readAveragedADC(int pin, int samples = 16) {
  long sum = 0;
  for (int i = 0; i < samples; i++) {
    sum += analogRead(pin);
    delayMicroseconds(250);
  }
  return (int)(sum / samples);
}

float readSoilMoisturePercent() {
  int raw = readAveragedADC(PIN_MOISTURE_AO);
  float pct = ((float)(ADC_DRY_VALUE - raw) / (float)(ADC_DRY_VALUE - ADC_WET_VALUE)) * 100.0f;
  return constrain(pct, 0.0f, 100.0f);
}

float readSoilPh() {
  int raw = readAveragedADC(PIN_PH_PO);
  float adcVoltage = ((float)raw / 4095.0f) * 3.3f;
  float probeVoltage = adcVoltage * PH_DIVIDER_RATIO;
  float ph = 7.0f + ((probeVoltage - PH_NEUTRAL_VOLT) / PH_SLOPE_V_PER_PH);
  return constrain(ph, 0.0f, 14.0f);
}

void readLightMetrics(float& outLux, float& outPercent) {
  int raw = readAveragedADC(PIN_LDR_AO);
  int normalized = LDR_INVERTED ? (4095 - raw) : raw;
  outPercent = constrain(((float)normalized / 4095.0f) * 100.0f, 0.0f, 100.0f);
  outLux = (outPercent / 100.0f) * LDR_MAX_LUX;
}

void ensureWiFiConnected() {
  if (WiFi.status() == WL_CONNECTED) return;
  unsigned long now = millis();
  if (now - lastWiFiRetryMs < 15000UL) return; // Avoid interrupting active Wi-Fi join
  lastWiFiRetryMs = now;
  Serial.println("[WiFi] Reconnecting...");
  WiFi.disconnect();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

// ============================================================================
// 7. OFFLINE & TIMER FAILSAFE GUARDRAILS
// ============================================================================
void enforceLocalFailsafes(float currentMoisture) {
  unsigned long now = millis();

  // 1. Hard Moisture Cap: prevent waterlogging regardless of backend state
  if (pumpActive && currentMoisture >= FAILSAFE_MAX_MOISTURE) {
    Serial.println("[FAILSAFE] Moisture >= 65% reached -> Forcing Pump OFF");
    setPumpRelay(false);
    return;
  }

  // 2. Local Scheduled Duration Expiration
  if (pumpActive && targetDurationMs > 0 && (now - pumpStartMs >= targetDurationMs)) {
    Serial.println("[TIMER] Irrigation duration elapsed -> Turning Pump OFF");
    setPumpRelay(false);
    return;
  }

  // 3. Wi-Fi / Backend Disconnected Failsafe
  bool backendTimedOut = (now - lastBackendOkMs) > OFFLINE_TIMEOUT_MS;
  if (backendTimedOut) {
    if (pumpActive && (now - offlineWindowMs >= MAX_OFFLINE_PUMP_MS)) {
      Serial.println("[OFFLINE FAILSAFE] Max offline pump runtime reached -> Turning Pump OFF");
      setPumpRelay(false);
    } else if (!pumpActive && currentMoisture < FAILSAFE_CRITICAL_DRY) {
      Serial.println("[OFFLINE FAILSAFE] Critical dry soil (<20%) -> Starting bounded 60s pulse");
      setPumpRelay(true, 60);
    }
  }
}

// ============================================================================
// 8. TELEMETRY TRANSMISSION & COMMAND PARSING
// ============================================================================
void sendTelemetryAndSyncPump(
  float moisture,
  float tempC,
  float humidity,
  float lightPct,
  float lightLux,
  float soilPh
) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("[HTTP] Wi-Fi offline; skipping POST and relying on local failsafe.");
    return;
  }

  HTTPClient http;
  http.setTimeout(5000);
  http.begin(BACKEND_URL);
  http.addHeader("Content-Type", "application/json");

  // Build exact SensorPayload JSON expected by FastAPI /api/sensor-data
  JsonDocument reqDoc;
  reqDoc["device_id"]     = DEVICE_ID;
  reqDoc["soil_moisture"] = roundf(moisture * 10.0f) / 10.0f;
  reqDoc["temperature"]   = roundf(tempC * 10.0f) / 10.0f;
  reqDoc["humidity"]      = roundf(humidity * 10.0f) / 10.0f;
  reqDoc["light_percent"] = roundf(lightPct * 10.0f) / 10.0f;
  reqDoc["light_lux"]     = roundf(lightLux * 10.0f) / 10.0f;
  reqDoc["soil_ph"]       = roundf(soilPh * 100.0f) / 100.0f;
  reqDoc["pump_active"]   = pumpActive;

  String jsonBody;
  serializeJson(reqDoc, jsonBody);

  int httpCode = http.POST(jsonBody);
  if (httpCode == 200) {
    lastBackendOkMs = millis();
    String responseStr = http.getString();

    JsonDocument resDoc;
    DeserializationError err = deserializeJson(resDoc, responseStr);
    if (!err) {
      bool cmdPump    = resDoc["pump_command"] | false;
      int durationSec = resDoc["duration_sec"] | 0;
      const char* aiSummary = resDoc["ai_summary"] | "";

      setPumpRelay(cmdPump, (unsigned long)max(0, durationSec));
      Serial.printf(
        "[AI CMD] pump_command=%s | duration=%ds | summary=%s\n",
        cmdPump ? "ON" : "OFF",
        durationSec,
        aiSummary
      );
    } else {
      Serial.printf("[JSON] Parse error: %s\n", err.c_str());
    }
  } else {
    Serial.printf("[HTTP] POST failed, code=%d\n", httpCode);
  }

  http.end();
}

// ============================================================================
// 9. SETUP & NON-BLOCKING LOOP
// ============================================================================
void setup() {
  Serial.begin(115200);
  delay(300);

  // Initialize relay OFF before setting OUTPUT to avoid startup glitch
  digitalWrite(PIN_RELAY_IN, RELAY_ACTIVE_LOW ? HIGH : LOW);
  pinMode(PIN_RELAY_IN, OUTPUT);
  setPumpRelay(false);

  analogReadResolution(12); // 0 - 4095
  analogSetAttenuation(ADC_11db); // Full 0 - 3.3V ADC range

  dht.begin();

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("[WiFi] Connecting");
  unsigned long startWait = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startWait < 12000UL) {
    delay(400);
    Serial.print(".");
  }
  Serial.println();
  if (WiFi.status() == WL_CONNECTED) {
    Serial.print("[WiFi] Connected! ESP32 IP: ");
    Serial.println(WiFi.localIP());
    lastBackendOkMs = millis();
  } else {
    Serial.println("[WiFi] Initial connect timed out; will retry non-blocking.");
  }
}

void loop() {
  unsigned long now = millis();

  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;

    ensureWiFiConnected();

    float moisture = readSoilMoisturePercent();
    float soilPh   = readSoilPh();
    float lightLux = 0.0f;
    float lightPct = 0.0f;
    readLightMetrics(lightLux, lightPct);

    float t = dht.readTemperature();
    float h = dht.readHumidity();
    if (!isnan(t)) lastValidTemp = t;
    if (!isnan(h)) lastValidHumidity = h;

    Serial.printf(
      "[SENSORS] Moisture=%.1f%% | Temp=%.1fC | Hum=%.1f%% | Light=%.0flux | pH=%.2f | Pump=%s\n",
      moisture, lastValidTemp, lastValidHumidity, lightLux, soilPh, pumpActive ? "ON" : "OFF"
    );

    enforceLocalFailsafes(moisture);
    sendTelemetryAndSyncPump(moisture, lastValidTemp, lastValidHumidity, lightPct, lightLux, soilPh);
    enforceLocalFailsafes(moisture);
  }
}
```
