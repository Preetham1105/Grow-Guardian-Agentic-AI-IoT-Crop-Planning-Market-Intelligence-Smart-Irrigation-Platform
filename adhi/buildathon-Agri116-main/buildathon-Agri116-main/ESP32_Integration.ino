/*
 * GROW GUARDIAN - ESP32 Field Node Firmware
 * Hardware:
 *   - Capacitive Soil Moisture Sensor (ADC GPIO 34)
 *   - DHT22 Temperature & Humidity Sensor (Digital GPIO 26)
 *   - Analog Soil pH Probe (ADC GPIO 35)
 *   - Relay Module controlling Water Pump (Digital GPIO 25)
 *   - Physical Hardware Safety Enable Switch (Digital GPIO 27 -> GND = Armed)
 *
 * SAFETY:
 *   - Physical relay only energizes when BOTH hardware safety switch is armed AND
 *     backend/Firebase pump authorization is granted (pumpOn == true, safetyAuthorized == true,
 *     emergencyStop == false) within max runtime limit.
 *   - WiFi/server disconnect immediately shuts pump OFF.
 */

#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

// ================= WIFI & BACKEND CONFIG =================
#define WIFI_SSID          "YOUR_WIFI_SSID"
#define WIFI_PASSWORD      "YOUR_WIFI_PASSWORD"
#define API_BASE_URL       "http://192.168.1.100:8000"
#define ESP32_DEVICE_TOKEN "grow-guardian-esp32-secret"
#define FARM_ID            "farm-mandya-01"
#define DEVICE_ID          "esp32-gg-01"

// ================= PIN DEFINITIONS =================
#define DHT_PIN               26
#define DHT_TYPE              DHT22
#define SOIL_MOISTURE_PIN     34
#define PH_SENSOR_PIN         35
#define RELAY_PUMP_PIN        25
#define SAFETY_INTERLOCK_PIN  27

#define RELAY_ON              HIGH
#define RELAY_OFF             LOW

// Capacitive probe calibration (dry vs submerged ADC counts)
const int SOIL_DRY_ADC = 3450;
const int SOIL_WET_ADC = 1400;
const unsigned long MAX_LOCAL_RUN_MS = 25UL * 60UL * 1000UL;

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastTelemetryMs = 0;
unsigned long lastCommandPollMs = 0;
unsigned long pumpStartMs = 0;
bool pumpActive = false;

float readSoilMoisturePercent() {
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

void setPumpRelay(bool on) {
  if (on && !pumpActive) {
    pumpStartMs = millis();
  }
  pumpActive = on;
  digitalWrite(RELAY_PUMP_PIN, on ? RELAY_ON : RELAY_OFF);
}

void sendSensorTelemetry() {
  if (WiFi.status() != WL_CONNECTED) return;

  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();
  if (isnan(temperature) || isnan(humidity)) {
    Serial.println("[DHT22] Read failed; skipping frame.");
    return;
  }

  float soilMoisture = readSoilMoisturePercent();
  float soilPh = readSoilPh();

  StaticJsonDocument<320> doc;
  doc["farm_id"] = FARM_ID;
  doc["device_id"] = DEVICE_ID;
  doc["soil_moisture"] = roundf(soilMoisture * 100) / 100.0;
  doc["temperature"] = roundf(temperature * 100) / 100.0;
  doc["humidity"] = roundf(humidity * 100) / 100.0;
  doc["soil_ph"] = roundf(soilPh * 100) / 100.0;
  doc["source"] = "esp32";

  String body;
  serializeJson(doc, body);

  HTTPClient http;
  http.begin(String(API_BASE_URL) + "/api/sensors/ingest");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", ESP32_DEVICE_TOKEN);

  int statusCode = http.POST(body);
  Serial.printf("[Telemetry] POST %d -> %s\n", statusCode, body.c_str());
  http.end();
}

void pollPumpSafetyAndCommand() {
  bool hardwareArmed = (digitalRead(SAFETY_INTERLOCK_PIN) == LOW);
  if (!hardwareArmed || WiFi.status() != WL_CONNECTED) {
    setPumpRelay(false);
    return;
  }

  if (pumpActive && (millis() - pumpStartMs >= MAX_LOCAL_RUN_MS)) {
    Serial.println("[Safety] Max local pump runtime exceeded -> Relay OFF.");
    setPumpRelay(false);
    return;
  }

  HTTPClient http;
  http.begin(String(API_BASE_URL) + "/api/irrigation/esp32-command?farm_id=" + String(FARM_ID));
  http.addHeader("X-Device-Token", ESP32_DEVICE_TOKEN);

  int code = http.GET();
  if (code == 200) {
    StaticJsonDocument<256> doc;
    if (!deserializeJson(doc, http.getString())) {
      bool allowRelay = doc["relay_energize"] | false;
      setPumpRelay(hardwareArmed && allowRelay);
    } else {
      setPumpRelay(false);
    }
  } else {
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
  Serial.println("Grow Guardian ESP32 Node Ready (Pump locked OFF until authorized).");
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
    pollPumpSafetyAndCommand();
  }
  if (now - lastTelemetryMs >= 10000) {
    lastTelemetryMs = now;
    sendSensorTelemetry();
  }
}
