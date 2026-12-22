/*
 * Agentic AI-Based IoT System for Sustainable Crop Planning & Resource Optimization
 * ESP32 Field Node Firmware
 *
 * Sensors:
 *   - Capacitive Soil Moisture Sensor (Analog GPIO 34)
 *   - DHT22 Temperature & Humidity Sensor (Digital GPIO 26)
 *   - Analog Soil pH Probe (Analog GPIO 35)
 *   - LDR Photoresistor Light Sensor (Analog GPIO 32)
 *
 * Actuators & Hardware Safety Interlock:
 *   - Relay Module controlling Water Pump (Digital GPIO 25, Active LOW or HIGH per module)
 *   - Physical Hardware Safety Enable Switch (Digital GPIO 27, INPUT_PULLUP -> LOW = Armed)
 *
 * SAFETY RULE:
 *   The pump relay can ONLY turn ON if:
 *     1. Physical SAFETY_INTERLOCK_PIN is enabled (grounded), AND
 *     2. Backend GET /api/irrigation/{FARM_ID}/device-command returns
 *        pump_safety_armed == true AND pump_authorized == true.
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <DHT.h>

// ================= WIFI & BACKEND CONFIG =================
const char* WIFI_SSID          = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD      = "YOUR_WIFI_PASSWORD";
const char* API_BASE_URL       = "http://192.168.1.100:8000";
const char* ESP32_DEVICE_TOKEN = "esp32-agri-node-01-secret";
const int   FARM_ID            = 1;
const char* DEVICE_ID          = "esp32-node-01";

// ================= PIN DEFINITIONS =================
#define DHT_PIN               26
#define DHT_TYPE              DHT22
#define SOIL_MOISTURE_PIN     34
#define PH_SENSOR_PIN         35
#define LDR_LIGHT_PIN         32
#define RELAY_PUMP_PIN        25
#define SAFETY_INTERLOCK_PIN  27   // Connect toggle switch to GND to arm hardware

// Adjust for your relay polarity (many optocoupler relays are active LOW)
#define RELAY_ON              HIGH
#define RELAY_OFF             LOW

// Calibration constants (adjust with your probe datasheet / wet-dry test)
const int SOIL_DRY_ADC = 3400;
const int SOIL_WET_ADC = 1400;

DHT dht(DHT_PIN, DHT_TYPE);
unsigned long lastTelemetryMs = 0;
unsigned long lastCommandPollMs = 0;
const unsigned long TELEMETRY_INTERVAL_MS = 10000;
const unsigned long COMMAND_POLL_INTERVAL_MS = 4000;

float readSoilMoisturePercent() {
  int raw = analogRead(SOIL_MOISTURE_PIN);
  float pct = map(raw, SOIL_DRY_ADC, SOIL_WET_ADC, 0, 100);
  return constrain(pct, 0.0f, 100.0f);
}

float readSoilPh() {
  int raw = analogRead(PH_SENSOR_PIN);
  float voltage = (raw / 4095.0f) * 3.3f;
  // Standard linear calibration curve (neutral 7.0 around ~1.65V after divider)
  float ph = 7.0f + ((1.65f - voltage) * 3.5f);
  return constrain(ph, 0.0f, 14.0f);
}

float readLightLux() {
  int raw = analogRead(LDR_LIGHT_PIN);
  float normalized = raw / 4095.0f;
  return normalized * 80000.0f;
}

void ensureWifiConnected() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int retries = 0;
  while (WiFi.status() != WL_CONNECTED && retries < 20) {
    delay(500);
    retries++;
  }
}

void sendSensorTelemetry() {
  if (WiFi.status() != WL_CONNECTED) return;

  float temperature = dht.readTemperature();
  float humidity = dht.readHumidity();
  if (isnan(temperature) || isnan(humidity)) {
    Serial.println("[DHT22] Read failed; skipping frame to avoid corrupt data.");
    return;
  }

  float soilMoisture = readSoilMoisturePercent();
  float soilPh = readSoilPh();
  float lightLux = readLightLux();

  StaticJsonDocument<384> doc;
  doc["farm_id"] = FARM_ID;
  doc["device_id"] = DEVICE_ID;
  doc["soil_moisture"] = roundf(soilMoisture * 100) / 100.0;
  doc["temperature"] = roundf(temperature * 100) / 100.0;
  doc["humidity"] = roundf(humidity * 100) / 100.0;
  doc["soil_ph"] = roundf(soilPh * 100) / 100.0;
  doc["light_intensity"] = roundf(lightLux * 10) / 10.0;
  doc["source"] = "esp32";

  String body;
  serializeJson(doc, body);

  HTTPClient http;
  String url = String(API_BASE_URL) + "/api/sensors/ingest";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-Device-Token", ESP32_DEVICE_TOKEN);

  int statusCode = http.POST(body);
  Serial.printf("[Telemetry] POST %d -> %s\n", statusCode, body.c_str());
  http.end();
}

void pollPumpAuthorizationAndSafety() {
  // Default fail-safe: pump OFF
  bool hardwareArmed = (digitalRead(SAFETY_INTERLOCK_PIN) == LOW);
  if (!hardwareArmed) {
    digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
    return;
  }

  HTTPClient http;
  String url = String(API_BASE_URL) + "/api/irrigation/" + String(FARM_ID) + "/device-command";
  http.begin(url);
  http.addHeader("X-Device-Token", ESP32_DEVICE_TOKEN);

  int statusCode = http.GET();
  if (statusCode == 200) {
    String resp = http.getString();
    StaticJsonDocument<256> doc;
    DeserializationError err = deserializeJson(doc, resp);
    if (!err) {
      bool serverArmed = doc["pump_safety_armed"] | false;
      bool authorized = doc["pump_authorized"] | false;
      if (hardwareArmed && serverArmed && authorized) {
        digitalWrite(RELAY_PUMP_PIN, RELAY_ON);
      } else {
        digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
      }
    } else {
      digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
    }
  } else {
    digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
  }
  http.end();
}

void setup() {
  Serial.begin(115200);
  pinMode(RELAY_PUMP_PIN, OUTPUT);
  digitalWrite(RELAY_PUMP_PIN, RELAY_OFF);
  pinMode(SAFETY_INTERLOCK_PIN, INPUT_PULLUP);

  dht.begin();
  ensureWifiConnected();
  Serial.println("ESP32 Agri Node booted (Pump Relay locked OFF until safety armed + authorized).");
}

void loop() {
  ensureWifiConnected();
  unsigned long now = millis();

  if (now - lastCommandPollMs >= COMMAND_POLL_INTERVAL_MS) {
    lastCommandPollMs = now;
    pollPumpAuthorizationAndSafety();
  }

  if (now - lastTelemetryMs >= TELEMETRY_INTERVAL_MS) {
    lastTelemetryMs = now;
    sendSensorTelemetry();
  }
}
