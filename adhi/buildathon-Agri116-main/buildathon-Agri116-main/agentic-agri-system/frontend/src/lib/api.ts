import type {
  AgentChatResponse,
  AgentDecisionItem,
  AgentEvaluateResult,
  AlertItem,
  AuthResponse,
  CropModelInfo,
  CropRecommendation,
  Farm,
  FarmOverview,
  FertilizerAnalysis,
  IrrigationHistoryItem,
  IrrigationPlan,
  ReportsSummary,
  ResourceReport,
  SensorReading,
  User,
  WeatherData,
} from "../types/agri";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "";
const TOKEN_KEY = "agri_agent_token";

export function getAuthToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string | null) {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!resp.ok) {
    let detail = `HTTP ${resp.status}`;
    try {
      const errBody = await resp.json();
      detail = errBody.detail || errBody.message || detail;
    } catch {
      // keep default status text
    }
    throw new Error(detail);
  }
  return resp.json() as Promise<T>;
}

export const api = {
  // Auth
  register: (payload: { full_name: string; email: string; password: string; role: string }) =>
    apiRequest<AuthResponse>("/api/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  login: (payload: { email: string; password: string }) =>
    apiRequest<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => apiRequest<User>("/api/auth/me"),

  // Farms & Overview
  listFarms: () => apiRequest<Farm[]>("/api/farms"),
  createFarm: (payload: {
    name: string;
    location_name: string;
    latitude: number;
    longitude: number;
    area_hectares: number;
    soil_type: string;
    current_crop: string;
    water_tank_capacity_liters: number;
    water_available_liters: number;
  }) =>
    apiRequest<Farm>("/api/farms", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateFarm: (farmId: number, payload: Partial<Farm>) =>
    apiRequest<Farm>(`/api/farms/${farmId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  getOverview: (farmId: number) => apiRequest<FarmOverview>(`/api/farms/${farmId}/overview`),

  // Sensors
  getLatestSensor: (farmId: number) => apiRequest<SensorReading>(`/api/sensors/${farmId}/latest`),
  getSensorHistory: (farmId: number, limit = 48) =>
    apiRequest<SensorReading[]>(`/api/sensors/${farmId}/history?limit=${limit}`),
  simulateTick: (farmId: number) =>
    apiRequest<SensorReading>(`/api/sensors/${farmId}/simulate-tick`, { method: "POST" }),
  toggleSimulator: (farmId: number, enabled: boolean) =>
    apiRequest<{ farm_id: number; simulation_enabled: boolean }>(`/api/sensors/${farmId}/simulator`, {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),

  // Crops ML
  getCropModelInfo: () => apiRequest<CropModelInfo>("/api/crops/model-info"),
  recommendCrop: (payload: {
    farm_id: number;
    nitrogen: number;
    phosphorus: number;
    potassium: number;
    temperature: number;
    humidity: number;
    soil_ph: number;
    rainfall: number;
  }) =>
    apiRequest<CropRecommendation>("/api/crops/recommend", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCropHistory: (farmId: number) =>
    apiRequest<CropRecommendation[]>(`/api/crops/${farmId}/history`),

  // Smart Irrigation
  getIrrigationPlan: (farmId: number) =>
    apiRequest<IrrigationPlan>(`/api/irrigation/${farmId}/plan`),
  setPumpSafetyArm: (farmId: number, armed: boolean) =>
    apiRequest<{ farm_id: number; pump_safety_armed: boolean; pump_active: boolean }>(
      `/api/irrigation/${farmId}/safety-arm`,
      {
        method: "POST",
        body: JSON.stringify({ armed }),
      }
    ),
  authorizePump: (
    farmId: number,
    payload: {
      action: "start" | "stop";
      duration_minutes: number;
      user_authorized: boolean;
      safety_code: string;
      trigger_source?: string;
      notes?: string;
    }
  ) =>
    apiRequest<IrrigationHistoryItem>(`/api/irrigation/${farmId}/authorize`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getIrrigationHistory: (farmId: number) =>
    apiRequest<IrrigationHistoryItem[]>(`/api/irrigation/${farmId}/history`),

  // Fertilizer & Resources
  analyzeFertilizer: (farmId: number, crop?: string) =>
    apiRequest<FertilizerAnalysis>(
      `/api/fertilizer/${farmId}/analyze${crop ? `?crop=${encodeURIComponent(crop)}` : ""}`,
      { method: "POST" }
    ),
  getResourceReport: (farmId: number) =>
    apiRequest<ResourceReport>(`/api/fertilizer/${farmId}/resource-report`),

  // Weather
  getWeather: (farmId: number) => apiRequest<WeatherData>(`/api/weather/${farmId}`),

  // Alerts
  getAlerts: (farmId: number) => apiRequest<AlertItem[]>(`/api/alerts/${farmId}`),
  evaluateAlerts: (farmId: number) =>
    apiRequest<AlertItem[]>(`/api/alerts/${farmId}/evaluate`, { method: "POST" }),
  acknowledgeAlert: (alertId: number) =>
    apiRequest<AlertItem>(`/api/alerts/${alertId}/acknowledge`, { method: "POST" }),

  // Agentic AI & Chat
  getAgentStatus: () =>
    apiRequest<{
      ollama_online: boolean;
      status_detail: string;
      ollama_base_url: string;
      configured_model: string;
    }>("/api/agent/status"),
  evaluateAgent: (farmId: number) =>
    apiRequest<AgentEvaluateResult>(`/api/agent/${farmId}/evaluate`, { method: "POST" }),
  getAgentDecisions: (farmId: number) =>
    apiRequest<AgentDecisionItem[]>(`/api/agent/${farmId}/decisions`),
  chatAgent: (payload: {
    farm_id: number;
    message: string;
    history: Array<{ role: "user" | "assistant"; content: string }>;
  }) =>
    apiRequest<AgentChatResponse>("/api/agent/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Reports
  getReportsSummary: (farmId: number) =>
    apiRequest<ReportsSummary>(`/api/reports/${farmId}/summary`),
  downloadCsvReport: async (farmId: number) => {
    const token = getAuthToken();
    const resp = await fetch(`${API_BASE}/api/reports/${farmId}/export-csv`, {
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!resp.ok) throw new Error(`Export failed (${resp.status})`);
    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `farm_${farmId}_sensor_report.csv`;
    a.click();
    URL.revokeObjectURL(url);
  },
};
