/*
 * GROW GUARDIAN - ESP32 Field Node Firmware
 * Hardware:
 *   - Capacitive Soil Moisture Sensor (GPIO 34)
 *   - DHT22 Temperature & Humidity Sensor (GPIO 26)
 *   - Analog Soil pH Sensor (GPIO 35)
 *   - Optional LDR Light Sensor (GPIO 32)
 *   - Relay Module driving DC Water Pump (GPIO 25)
 *   - Physical Safety Interlock Toggle Switch (GPIO 27 -> GND = Armed)
 *
 * SAFETY:
 *   1. Physical SAFETY_INTERLOCK_PIN must be grounded (armed).
 *   2. Backend /api/pump/esp32-command must return relay_energize == true
 *      (requires safety_authorized == true, emergency_stop == false, within max_runtime).
 *   3. If WiFi/API drops or exceeds MAX_LOCAL_RUN_MS, relay shuts OFF automatically.
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

const char* WIFI_SSID          = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD      = "YOUR_WIFI_PASSWORD";
const char* API_BASE_URL       = "http://192.168.1.100:8000";
const char* ESP32_DEVICE_TOKEN = "grow-guardian-esp32-secret";
const char* FARM_ID            = "farm-mandya-01";
const char* DEVICE_ID          = "esp32-gg-01";

#define DHT_PIN               26
#define DHT_TYPE              DHT22
#define SOIL_MOISTURE_PIN     34
#define PH_SENSOR_PIN         35
#define LDR_LIGHT_PIN         32
#define RELAY_PUMP_PIN        25
#define SAFETY_INTERLOCK_PIN  27

#define RELAY_ON              HIGH
#define RELAY_OFF             LOW

const int SOIL_DRY_ADC = 3450;
const int SOIL_WET_ADC = 1400;
const unsigned long MAX_LOCAL_RUN_MS = 25UL * 60UL * 1000UL;

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastTelemetryMs = 0;
unsigned long lastCommandPollMs = 0;
unsigned long pumpStartMs = 0;
bool pumpState = false;

float readSoilMoisture() {
  int raw = analogRead(SOIL_MOISTURE_PIN);
  float pct = map(raw, SOIL_DRY_ADC, SOIL_WET_ADC, 0, 100);
  return constrain(pct, 0.0f, 100.0f);
}

float readSoilPh() {
  int raw = analogRead(PH_SENSOR_PIN);
  float voltage = (raw / 4095.0f) * 3.3f;
  float ph = 7.0f + ((1.65f - voltage) * 3.5f);
  return constrain(ph, 0.0f, 14.0f);
}

float readLightLux() {
  return (analogRead(LDR_LIGHT_PIN) / 4095.0f) * 75000.0f;
}

void setPumpRelay(bool turnOn) {
  if (turnOn && !pumpState) {
    pumpStartMs = millis();
  }
  pumpState = turnOn;
  digitalWrite(RELAY_PUMP_PIN, turnOn ? RELAY_ON : RELAY_OFF);
}

void sendTelemetry() {
  if (WiFi.status() != WL_CONNECTED) return;
  float temp = dht.readTemperature();
  float hum = dht.readHumidity();
  if (isnan(temp) || isnan(hum)) {
    Serial.println("[DHT22] Read failed; skipping.");
    return;
  }

  StaticJsonDocument<384> doc;
  doc["farm_id"] = FARM_ID;
  doc["device_id"] = DEVICE_ID;
  doc["soil_moisture"] = roundf(readSoilMoisture() * 100) / 100.0;
  doc["temperature"] = roundf(temp * 100) / 100.0;
  doc["humidity"] = roundf(hum * 100) / 100.0;
  doc["soil_ph"] = roundf(readSoilPh() * 100) / 100.0;
  doc["light_intensity"] = roundf(readLightLux() * 10) / 10.0;
  doc["source"] = "esp32";

  String body;
  serializeJson(doc, body);

  HTTPClient http;
  http.begin(String(API_BASE_URL) + "/api/sensors/ingest");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", ESP32_DEVICE_TOKEN);
  int code = http.POST(body);
  Serial.printf("[Telemetry] POST %d\n", code);
  http.end();
}

void pollPumpCommand() {
  bool hardwareArmed = (digitalRead(SAFETY_INTERLOCK_PIN) == LOW);
  if (!hardwareArmed || WiFi.status() != WL_CONNECTED) {
    setPumpRelay(false);
    return;
  }

  if (pumpState && (millis() - pumpStartMs >= MAX_LOCAL_RUN_MS)) {
    Serial.println("[Safety] Local max pump runtime reached -> Relay OFF.");
    setPumpRelay(false);
    return;
  }

  HTTPClient http;
  http.begin(String(API_BASE_URL) + "/api/pump/esp32-command?farm_id=" + String(FARM_ID));
  http.addHeader("X-Device-Token", ESP32_DEVICE_TOKEN);
  int code = http.GET();

  if (code == 200) {
    StaticJsonDocument<256> doc;
    if (!deserializeJson(doc, http.getString())) {
      bool allow = doc["relay_energize"] | false;
      setPumpRelay(hardwareArmed && allow);
    } else {
      setPumpRelay(false);
    }
  } else {
    // Disconnection / HTTP error fail-safe
    setPumpRelay(false);
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(RELAY_PUMP_PIN, OUTPUT);
  digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
  pinMode(SAFETY_INTERLOCK_PIN, INPUT_PULLUP);
  dht.begin();

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
  }
  Serial.println("Grow Guardian ESP32 Node Ready (Pump locked OFF).");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) {
    setPumpRelay(false);
    WiFi.reconnect();
    delay(1000);
    return;
  }

  unsigned long now = millis();
  if (now - lastCommandPollMs >= 4000) {
    lastCommandPollMs = now;
    pollPumpCommand();
  }
  if (now - lastTelemetryMs >= 10000) {
    lastTelemetryMs = now;
    sendTelemetry();
  }
}
