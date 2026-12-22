export type PageKey =
  | "dashboard"
  | "sensors"
  | "crops"
  | "agent"
  | "irrigation"
  | "fertilizer"
  | "weather"
  | "alerts"
  | "reports"
  | "settings";

export interface User {
  id: number;
  full_name: string;
  email: string;
  role: string;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface Farm {
  id: number;
  owner_id: number;
  name: string;
  location_name: string;
  latitude: number;
  longitude: number;
  area_hectares: number;
  soil_type: string;
  current_crop: string;
  water_tank_capacity_liters: number;
  water_available_liters: number;
  moisture_min_threshold: number;
  moisture_max_threshold: number;
  temp_max_threshold: number;
  ph_min_threshold: number;
  ph_max_threshold: number;
  simulation_enabled: boolean;
  pump_safety_armed: boolean;
  pump_active: boolean;
  pump_authorized_until: string | null;
  esp32_device_id: string;
  created_at: string;
  updated_at: string;
}

export interface SensorReading {
  id: number;
  farm_id: number;
  soil_moisture: number;
  temperature: number;
  humidity: number;
  soil_ph: number;
  light_intensity: number;
  nitrogen: number;
  phosphorus: number;
  potassium: number;
  rainfall_mm: number;
  water_available_liters: number;
  source: string;
  data_type: string;
  device_id: string;
  recorded_at: string;
}

export interface ForecastDay {
  date: string;
  condition: string;
  temp_min_c: number;
  temp_max_c: number;
  precipitation_mm: number;
  precipitation_probability_pct: number;
  humidity_pct: number;
  wind_kmh: number;
}

export interface WeatherData {
  provider: string;
  fallback_mode: boolean;
  location_name: string;
  latitude: number;
  longitude: number;
  temperature_c: number;
  humidity_pct: number;
  rainfall_mm: number;
  wind_kmh: number;
  condition: string;
  irrigation_advisory: string;
  forecast: ForecastDay[];
  fetched_at: string;
}

export interface IrrigationPlan {
  farm_id: number;
  current_crop: string;
  measured_soil_moisture: number;
  moisture_min_threshold: number;
  moisture_target: number;
  irrigation_needed: boolean;
  recommended_duration_minutes: number;
  estimated_water_liters: number;
  water_available_liters: number;
  pump_active: boolean;
  pump_safety_armed: boolean;
  rain_delay_recommended: boolean;
  reason: string;
  data_type_note: string;
}

export interface IrrigationHistoryItem {
  id: number;
  farm_id: number;
  authorized_by_user_id: number | null;
  trigger_source: string;
  recommended_duration_minutes: number;
  actual_duration_minutes: number;
  estimated_water_liters: number;
  soil_moisture_before: number;
  soil_moisture_after: number | null;
  pump_status: string;
  pump_mode: string;
  safety_verified: boolean;
  notes: string;
  started_at: string;
  ended_at: string | null;
}

export interface CropAlternative {
  crop: string;
  confidence: number;
}

export interface CropRecommendation {
  id?: number;
  recommended_crop: string;
  confidence_score: number;
  alternatives: CropAlternative[];
  explanation: string;
  model_version: string;
  data_type: string;
  created_at?: string;
}

export interface CropModelInfo {
  model_name: string;
  model_version: string;
  accuracy: number;
  f1_macro: number;
  dataset_samples: number;
  supported_crops: string[];
  features: string[];
}

export interface NutrientStatus {
  nutrient: string;
  measured_or_input_mg_kg: number;
  target_mg_kg: number;
  deficit_mg_kg: number;
  status: string;
  data_source: string;
}

export interface FertilizerActionItem {
  nutrient: string;
  product_suggestion: string;
  dosage_kg_per_hectare: number;
  total_farm_kg: number;
  organic_alternative: string;
  application_timing: string;
  data_type: string;
}

export interface FertilizerAnalysis {
  id?: number;
  farm_id: number;
  crop_name: string;
  area_hectares: number;
  nutrient_statuses: NutrientStatus[];
  deficient_nutrients: string[];
  recommendations: FertilizerActionItem[];
  wastage_reduction_tips: string[];
  estimated_wastage_reduction_pct: number;
  data_type_note: string;
  created_at?: string;
}

export interface ResourceReport {
  farm_id: number;
  total_irrigation_events: number;
  total_estimated_water_liters: number;
  water_available_liters: number;
  water_tank_capacity_liters: number;
  baseline_flood_irrigation_liters: number;
  estimated_water_saved_liters: number;
  water_efficiency_pct: number;
  fertilizer_analyses_count: number;
  avg_wastage_reduction_pct: number;
  sensor_readings_count: number;
  active_alerts_count: number;
  recommendations_summary: string[];
}

export interface AlertItem {
  id: number;
  farm_id: number;
  alert_type: string;
  severity: "info" | "warning" | "critical" | string;
  title: string;
  message: string;
  metric_name: string;
  metric_value: number;
  threshold_value: number;
  is_acknowledged: boolean;
  acknowledged_at: string | null;
  created_at: string;
}

export interface AgentToolTrace {
  tool_name: string;
  arguments: Record<string, unknown>;
  result_summary: Record<string, unknown>;
}

export interface AgentEvaluateResult {
  decision_id: number;
  farm_id: number;
  ollama_used: boolean;
  ollama_status: string;
  llm_model: string;
  tools_invoked: AgentToolTrace[];
  anomaly_detected: boolean;
  recommended_crop: string | null;
  irrigation_needed: boolean;
  recommended_irrigation_minutes: number;
  estimated_water_liters: number;
  fertilizer_action: string;
  summary_reasoning: string;
  safety_note: string;
  created_at: string;
}

export interface AgentDecisionItem {
  id: number;
  farm_id: number;
  trigger_mode: string;
  ollama_used: boolean;
  llm_model: string;
  tools_invoked_json: AgentToolTrace[];
  anomaly_detected: boolean;
  recommended_crop: string | null;
  irrigation_needed: boolean;
  recommended_irrigation_minutes: number;
  estimated_water_liters: number;
  fertilizer_action: string;
  summary_reasoning: string;
  created_at: string;
}

export interface AgentChatResponse {
  reply: string;
  ollama_used: boolean;
  ollama_status: string;
  llm_model: string;
  tools_invoked: AgentToolTrace[];
  farm_context_snapshot: Record<string, unknown>;
}

export interface FarmOverview {
  farm: Farm;
  latest_sensor: SensorReading | null;
  weather: WeatherData;
  irrigation_plan: IrrigationPlan;
  active_alerts: AlertItem[];
  latest_agent_decision: AgentDecisionItem | null;
}

export interface ReportsSummary {
  resource_report: ResourceReport;
  averages: {
    avg_soil_moisture: number;
    avg_temperature: number;
    avg_soil_ph: number;
    samples_analyzed: number;
  };
  recent_irrigation: Array<{
    id: number;
    started_at: string;
    duration_min: number;
    water_liters: number;
    status: string;
    safety_verified: boolean;
  }>;
  recent_crop_recommendations: Array<{
    id: number;
    crop: string;
    confidence: number;
    created_at: string;
  }>;
  recent_agent_decisions: Array<{
    id: number;
    crop: string | null;
    irrigation_needed: boolean;
    ollama_used: boolean;
    created_at: string;
  }>;
}
