import type {
  AlertRecord,
  CropSelectionResponse,
  DashboardOverview,
  FarmProfile,
  IrrigationEvent,
  MarketAnalyticsResponse,
  MarketPricesResponse,
  PricePredictionResponse,
  PumpControlState,
  ResourceOptimizationReport,
  SensorReading,
} from "../types/growGuardian";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers as Record<string, string> | undefined),
    },
    ...options,
  });
  if (!resp.ok) {
    let msg = `HTTP ${resp.status}`;
    try {
      const err = await resp.json();
      msg = err.detail || err.message || msg;
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  getOverview: (farmId = "farm-mandya-01") =>
    request<DashboardOverview>(`/api/dashboard/overview?farm_id=${encodeURIComponent(farmId)}`),

  getSettings: (farmId = "farm-mandya-01") =>
    request<{
      farm: FarmProfile;
      pump_max_runtime_minutes: number;
      available_crops: string[];
    }>(`/api/dashboard/settings?farm_id=${encodeURIComponent(farmId)}`),

  updateSettings: (
    payload: Partial<FarmProfile> & { max_runtime_minutes?: number },
    farmId = "farm-mandya-01"
  ) =>
    request<{ farm: FarmProfile; pump: PumpControlState }>(
      `/api/dashboard/settings?farm_id=${encodeURIComponent(farmId)}`,
      { method: "PATCH", body: JSON.stringify(payload) }
    ),

  // Sensors
  getLatestSensor: (farmId = "farm-mandya-01") =>
    request<{ reading: SensorReading | null; connection_status: DashboardOverview["connection_status"] }>(
      `/api/sensors/latest?farm_id=${encodeURIComponent(farmId)}`
    ),
  getSensorHistory: (farmId = "farm-mandya-01", limit = 48) =>
    request<{ readings: SensorReading[] }>(
      `/api/sensors/history?farm_id=${encodeURIComponent(farmId)}&limit=${limit}`
    ),
  simulateTick: (farmId = "farm-mandya-01") =>
    request<{ reading: SensorReading; pump: PumpControlState; alerts_triggered: AlertRecord[] }>(
      `/api/sensors/simulate-tick?farm_id=${encodeURIComponent(farmId)}`,
      { method: "POST" }
    ),
  setSimulationMode: (enabled: boolean, farmId = "farm-mandya-01") =>
    request<{ simulation_enabled: boolean }>(
      `/api/sensors/simulation-mode?enabled=${enabled}&farm_id=${encodeURIComponent(farmId)}`,
      { method: "POST" }
    ),

  // Pump Control
  getPumpStatus: (farmId = "farm-mandya-01") =>
    request<{
      pump: PumpControlState;
      farm: FarmProfile;
      latest_sensor: SensorReading | null;
      connection_status: DashboardOverview["connection_status"];
      history: IrrigationEvent[];
    }>(`/api/pump/status?farm_id=${encodeURIComponent(farmId)}`),

  switchPumpMode: (mode: "auto" | "manual", farmId = "farm-mandya-01") =>
    request<{ pump: PumpControlState }>(`/api/pump/mode?farm_id=${encodeURIComponent(farmId)}`, {
      method: "POST",
      body: JSON.stringify({ mode }),
    }),

  sendPumpCommand: (
    payload: {
      action: "on" | "off" | "emergency_stop" | "reset_emergency";
      user_authorized?: boolean;
      safety_code?: string;
      operator_email?: string;
      notes?: string;
    },
    farmId = "farm-mandya-01"
  ) =>
    request<{ pump: PumpControlState }>(`/api/pump/command?farm_id=${encodeURIComponent(farmId)}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Market & Predictions
  getMarketPrices: (market = "Mandya", vegetable?: string, refresh = false) => {
    const params = new URLSearchParams({ state: "Karnataka", market, refresh: String(refresh) });
    if (vegetable) params.set("vegetable", vegetable);
    return request<MarketPricesResponse>(`/api/market/prices?${params.toString()}`);
  },
  getMarketAnalytics: (vegetable = "Tomato", market = "Mandya", period = "daily", days = 30) =>
    request<MarketAnalyticsResponse>(
      `/api/market/analytics?vegetable=${encodeURIComponent(vegetable)}&market=${encodeURIComponent(
        market
      )}&period=${period}&days=${days}`
    ),
  getPricePredictions: (vegetable = "Tomato", market = "Mandya") =>
    request<PricePredictionResponse>(
      `/api/market/predictions?vegetable=${encodeURIComponent(vegetable)}&market=${encodeURIComponent(market)}`
    ),

  // Agentic Crop Selection
  recommendCrop: (payload: Record<string, unknown>) =>
    request<CropSelectionResponse>("/api/crops/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCropHistory: (farmId = "farm-mandya-01") =>
    request<{ recommendations: CropSelectionResponse[] }>(
      `/api/crops/history?farm_id=${encodeURIComponent(farmId)}`
    ),

  // Ollama Assistant
  getAssistantStatus: () =>
    request<{ ollama_online: boolean; status_detail: string; model: string }>("/api/assistant/status"),
  chatAssistant: (payload: {
    farm_id: string;
    message: string;
    history: Array<{ role: "user" | "assistant"; content: string }>;
  }) =>
    request<{
      reply: string;
      ollama_used: boolean;
      ollama_status: string;
      model: string;
      tools_invoked: Array<{ tool_name: string; arguments: Record<string, unknown> }>;
    }>("/api/assistant/chat", { method: "POST", body: JSON.stringify(payload) }),

  // Resources, Alerts, Reports
  getResourceOptimization: (farmId = "farm-mandya-01") =>
    request<ResourceOptimizationReport>(`/api/resources/optimization?farm_id=${encodeURIComponent(farmId)}`),
  getFullReports: (farmId = "farm-mandya-01") =>
    request<{
      optimization: ResourceOptimizationReport;
      recent_sensors: SensorReading[];
      irrigation_logs: IrrigationEvent[];
      ai_decisions: Array<Record<string, unknown>>;
    }>(`/api/resources/reports?farm_id=${encodeURIComponent(farmId)}`),
  exportCsv: async (farmId = "farm-mandya-01") => {
    const resp = await fetch(`${API_BASE}/api/resources/export-csv?farm_id=${encodeURIComponent(farmId)}`);
    if (!resp.ok) throw new Error("CSV export failed.");
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `grow_guardian_${farmId}_report.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },
  getAlerts: (farmId = "farm-mandya-01") =>
    request<{ alerts: AlertRecord[] }>(`/api/alerts?farm_id=${encodeURIComponent(farmId)}`),
  evaluateAlerts: (farmId = "farm-mandya-01") =>
    request<{ created: AlertRecord[] }>(`/api/alerts/evaluate?farm_id=${encodeURIComponent(farmId)}`, {
      method: "POST",
    }),
  acknowledgeAlert: (alertId: string, farmId = "farm-mandya-01") =>
    request<{ alert: AlertRecord }>(
      `/api/alerts/${encodeURIComponent(alertId)}/acknowledge?farm_id=${encodeURIComponent(farmId)}`,
      { method: "POST" }
    ),
};
