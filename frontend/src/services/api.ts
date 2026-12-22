import type {
  AgentChatResponse,
  AlertItem,
  CropLifecycleItem,
  CropRecommendResponse,
  CropRotationRecord,
  DecisionEventItem,
  FarmSettings,
  GeocodingLocationResult,
  IrrigationStatusResponse,
  LanguageCode,
  LatestSensorsResponse,
  MandiAnalyticsResponse,
  MandiCommoditySummary,
  MandiPriceRecord,
  RegionalDistributionResponse,
  ResourceOptimizationSummary,
  SensorReading,
  VegetableCardData,
  WeatherForecast,
} from "../types/growGuardian";

const API_BASE = (() => {
  if (typeof window === "undefined") return "";
  const params = new URLSearchParams(window.location.search);
  const override = params.get("api");
  if (override) return override.replace(/\/+$/, "");
  if (window.location.protocol === "file:") return "http://127.0.0.1:8000";
  if (window.location.port && window.location.port !== "8000" && window.location.port !== "5173") {
    return `${window.location.protocol}//${window.location.hostname}:8000`;
  }
  return "";
})();

async function requestJson<T>(path: string, options: RequestInit = {}, timeoutMs = 12000): Promise<T> {
  const controller = new AbortController();
  const id = window.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE}${path}`, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      signal: controller.signal,
      ...options,
    });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status} on ${path}`);
    }
    return (await res.json()) as T;
  } finally {
    window.clearTimeout(id);
  }
}

export function fetchLatestSensors(deviceId = ""): Promise<LatestSensorsResponse> {
  const q = deviceId ? `?device_id=${encodeURIComponent(deviceId)}` : "";
  return requestJson(`/api/sensors/latest${q}`);
}

export function fetchSensorHistory(
  limit = 60,
  deviceId = "",
  range?: "24h" | "7d" | "30d"
): Promise<{
  count: number;
  range?: string | null;
  readings: SensorReading[];
}> {
  const q = `limit=${limit}${deviceId ? `&device_id=${encodeURIComponent(deviceId)}` : ""}${
    range ? `&range=${range}` : ""
  }`;
  return requestJson(`/api/sensors/history?${q}`);
}

export function ingestSimulatedSensorReading(payload: {
  device_id?: string;
  soil_moisture: number;
  temperature: number;
  humidity: number;
  soil_ph: number;
  water_availability_pct?: number;
  pump_active?: boolean;
  is_simulated?: boolean;
}) {
  return requestJson<{
    status: string;
    pump_command: boolean;
    duration_sec: number;
    ai_summary: string;
  }>("/api/sensors/ingest", {
    method: "POST",
    body: JSON.stringify({
      device_id: payload.device_id || "ESP32_MANDYA_01",
      pump_active: Boolean(payload.pump_active),
      is_simulated: payload.is_simulated ?? true,
      water_availability_pct: payload.water_availability_pct ?? 78.0,
      ...payload,
    }),
  });
}

export function simulateScenario(scenario: "normal_optimal" | "dry_drought" | "rain_incoming" | "heatwave_stress") {
  return requestJson<{ status: string; ai_summary: string }>("/api/simulate-scenario", {
    method: "POST",
    body: JSON.stringify({ scenario, device_id: "ESP32_MANDYA_01" }),
  });
}

export function fetchIrrigationStatus(limit = 20): Promise<IrrigationStatusResponse> {
  return requestJson(`/api/irrigation/status?limit=${limit}`);
}

export function postManualIrrigation(action: "pump_on" | "pump_off" | "emergency_stop" | "clear_emergency_stop", durationSec = 300) {
  return requestJson<{ status: string; message: string }>("/api/irrigation/manual", {
    method: "POST",
    body: JSON.stringify({ action, duration_sec: durationSec }),
  });
}

export function postIrrigationMode(payload: {
  mode: "auto" | "manual" | "human_approval";
  selected_crop?: string;
  moisture_trigger_pct?: number;
  moisture_target_pct?: number;
  max_runtime_safety_sec?: number;
  hardware_authorized?: boolean;
}) {
  return requestJson<{ status: string; message: string }>("/api/irrigation/mode", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function postPumpAction(payload: {
  action: "approve" | "complete" | "set_agent_mode";
  agent_mode?: "auto" | "human_approval";
  duration_sec?: number;
}) {
  return requestJson<{ status: string; message: string }>("/api/pump-override", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchMandiCommodities(state = "Karnataka", forceRefresh = false): Promise<{
  status: string;
  state: string;
  count: number;
  commodities: MandiCommoditySummary[];
  retrieved_at: string;
  cached: boolean;
  error: string | null;
}> {
  return requestJson(
    `/api/mandi/commodities?state=${encodeURIComponent(state)}&force_refresh=${forceRefresh}`,
    {},
    16000
  );
}

export function fetchMandiPrices(params: {
  commodity?: string;
  state?: string;
  district?: string;
  market?: string;
  date?: string;
  limit?: number;
  forceRefresh?: boolean;
}): Promise<{
  status: string;
  state: string;
  commodity: string | null;
  reporting_date: string | null;
  retrieved_at: string;
  count: number;
  records: MandiPriceRecord[];
  districts: string[];
  markets: string[];
  cached: boolean;
  error: string | null;
}> {
  const qs = new URLSearchParams();
  if (params.commodity) qs.set("commodity", params.commodity);
  qs.set("state", params.state || "Karnataka");
  if (params.district) qs.set("district", params.district);
  if (params.market) qs.set("market", params.market);
  if (params.date) qs.set("date", params.date);
  qs.set("limit", String(params.limit || 100));
  if (params.forceRefresh) qs.set("force_refresh", "true");
  return requestJson(`/api/mandi/prices?${qs.toString()}`, {}, 18000);
}

export function fetchVegetableCards(params: {
  state?: string;
  district?: string;
  market?: string;
  date?: string;
}): Promise<{
  status: string;
  state: string;
  count: number;
  cards: VegetableCardData[];
  highlights?: {
    highest_priced: Record<string, unknown> | null;
    lowest_priced: Record<string, unknown> | null;
    increasing: Array<Record<string, unknown>>;
    decreasing: Array<Record<string, unknown>>;
  };
  available_commodities: MandiCommoditySummary[];
  retrieved_at: string;
  error: string | null;
}> {
  const qs = new URLSearchParams();
  qs.set("state", params.state || "Karnataka");
  if (params.district) qs.set("district", params.district);
  if (params.market) qs.set("market", params.market);
  if (params.date) qs.set("date", params.date);
  return requestJson(`/api/mandi/cards?${qs.toString()}`, {}, 25000);
}

export function fetchMandiAnalytics(params: {
  commodity: string;
  state?: string;
  district?: string;
  market?: string;
  days?: number;
}): Promise<MandiAnalyticsResponse> {
  const qs = new URLSearchParams();
  qs.set("commodity", params.commodity);
  qs.set("state", params.state || "Karnataka");
  if (params.district) qs.set("district", params.district);
  if (params.market) qs.set("market", params.market);
  qs.set("days", String(params.days || 15));
  return requestJson(`/api/mandi/analytics?${qs.toString()}`, {}, 28000);
}

export function fetchCropRecommendations(payload: {
  soil_moisture?: number;
  temperature?: number;
  humidity?: number;
  soil_ph?: number;
  water_availability_pct?: number;
  state?: string;
  district?: string;
  soil_type?: string;
  area_acres?: number;
  nitrogen_n?: number;
  phosphorus_p?: number;
  potassium_k?: number;
  farmer_id?: string;
  plot_id?: string;
  include_trends?: boolean;
}): Promise<CropRecommendResponse> {
  return requestJson(
    "/api/crop/recommend",
    { method: "POST", body: JSON.stringify(payload) },
    28000
  );
}

export function fetchRegionalDistribution(
  state = "Karnataka",
  district = ""
): Promise<RegionalDistributionResponse> {
  const qs = new URLSearchParams();
  qs.set("state", state || "Karnataka");
  if (district) qs.set("district", district);
  return requestJson(`/api/crops/distribution?${qs.toString()}`);
}

export function registerRegionalCrop(payload: {
  state?: string;
  district: string;
  crop_name: string;
  registered_farmers: number;
}): Promise<RegionalDistributionResponse> {
  return requestJson("/api/crops/distribution/register", {
    method: "POST",
    body: JSON.stringify({ state: "Karnataka", ...payload }),
  });
}

export function fetchRotationHistory(
  farmerId = "",
  plotId = ""
): Promise<{
  status: string;
  farmer_id: string;
  count: number;
  records: CropRotationRecord[];
}> {
  const qs = new URLSearchParams();
  if (farmerId) qs.set("farmer_id", farmerId);
  if (plotId) qs.set("plot_id", plotId);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson(`/api/crops/rotation${suffix}`);
}

export function createRotationRecord(payload: {
  farmer_id?: string;
  plot_id?: string;
  crop_name: string;
  season: "Kharif" | "Rabi" | "Zaid";
  year: number;
  start_date: string;
  end_date: string;
  yield_notes?: string;
}): Promise<{ status: string; record: CropRotationRecord }> {
  return requestJson("/api/crops/rotation", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteRotationRecord(recordId: number) {
  return requestJson<{ status: string; id: number }>(`/api/crops/rotation/${recordId}`, {
    method: "DELETE",
  });
}

export function sendAgentChat(payload: {
  message: string;
  language: LanguageCode;
  history: Array<{ role: "user" | "assistant"; content: string }>;
}): Promise<AgentChatResponse> {
  return requestJson("/api/agent/chat", { method: "POST", body: JSON.stringify(payload) }, 30000);
}

export function fetchAlerts(): Promise<{
  status: string;
  unread_count: number;
  alerts: AlertItem[];
}> {
  return requestJson("/api/alerts");
}

export function acknowledgeAlert(alertId: number) {
  return requestJson<{ status: string }>(`/api/alerts/${alertId}/ack`, { method: "POST" });
}

export function fetchDecisionLog(limit = 15): Promise<{ count: number; events: DecisionEventItem[] }> {
  return requestJson(`/api/decision-log?limit=${limit}`);
}

export function fetchWeather(location?: string, live = false, forceRefresh = false): Promise<WeatherForecast> {
  const qs = new URLSearchParams();
  if (location) qs.set("location", location);
  if (live) qs.set("live", "true");
  if (forceRefresh) qs.set("force_refresh", "true");
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson(`/api/weather${suffix}`);
}

export function fetchWeatherForecastFull(forceRefresh = false): Promise<WeatherForecast> {
  return requestJson(`/api/weather/forecast?force_refresh=${forceRefresh}`);
}

export function fetchWeatherCurrent(): Promise<Record<string, unknown>> {
  return requestJson("/api/weather/current");
}

export function searchWeatherLocations(query: string): Promise<{
  status: string;
  query: string;
  count: number;
  results: GeocodingLocationResult[];
  error?: string;
}> {
  return requestJson(`/api/weather/location?q=${encodeURIComponent(query)}`);
}

export function updateFarmWeatherLocation(payload: {
  location: string;
  latitude: number;
  longitude: number;
  district?: string;
  state?: string;
}): Promise<{
  status: string;
  farm: FarmSettings;
  weather: WeatherForecast;
}> {
  return requestJson("/api/weather/location", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function fetchCropLifecycles(): Promise<{
  status: string;
  stages: string[];
  count: number;
  crops: CropLifecycleItem[];
}> {
  return requestJson("/api/crops/lifecycle");
}

export function createCropLifecycle(payload: {
  crop_name: string;
  variety: string;
  area_acres: number;
  soil_type: string;
  planting_date: string;
  expected_harvest_date?: string;
  current_stage_index?: number;
  notes?: string;
}) {
  return requestJson<{ status: string; crop: CropLifecycleItem }>("/api/crops/lifecycle", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function updateCropLifecycleStage(
  lifecycleId: number,
  payload: { current_stage_index?: number; status?: string; notes?: string }
) {
  return requestJson<{ status: string; crop: CropLifecycleItem }>(`/api/crops/lifecycle/${lifecycleId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function addCropLifecycleActivity(
  lifecycleId: number,
  payload: {
    activity_type: "irrigation" | "fertilizer" | "inspection" | "harvest";
    title: string;
    details?: string;
    quantity?: number;
    unit?: string;
  }
) {
  return requestJson<{ status: string; crop: CropLifecycleItem }>(
    `/api/crops/lifecycle/${lifecycleId}/activity`,
    { method: "POST", body: JSON.stringify(payload) }
  );
}

export function deleteCropLifecycle(lifecycleId: number) {
  return requestJson<{ status: string; id: number }>(`/api/crops/lifecycle/${lifecycleId}`, {
    method: "DELETE",
  });
}

export function fetchOptimizationSummary(): Promise<ResourceOptimizationSummary> {
  return requestJson("/api/optimization/summary");
}

export function getReportDownloadUrl(
  reportType: "sensor" | "irrigation" | "water" | "market" | "crop",
  format: "csv" | "pdf"
): string {
  return `${API_BASE}/api/reports/export?report_type=${encodeURIComponent(reportType)}&format=${encodeURIComponent(
    format
  )}`;
}

export function fetchReportsSummary() {
  return requestJson<Record<string, unknown>>("/api/reports/summary");
}

export function fetchSettings() {
  return requestJson<{
    status: string;
    farm: Record<string, unknown>;
    firebase: Record<string, unknown>;
    ollama: { base_url: string; model: string };
    mandi_api_base: string;
  }>("/api/settings");
}

export function updateSettings(payload: Record<string, unknown>) {
  return requestJson<{
    status: string;
    farm: Record<string, unknown>;
    firebase: Record<string, unknown>;
    ollama: { base_url: string; model: string };
  }>("/api/settings", { method: "POST", body: JSON.stringify(payload) });
}

export function formatClock(iso?: string | null): string {
  if (!iso) return "--:--";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "--:--";
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
