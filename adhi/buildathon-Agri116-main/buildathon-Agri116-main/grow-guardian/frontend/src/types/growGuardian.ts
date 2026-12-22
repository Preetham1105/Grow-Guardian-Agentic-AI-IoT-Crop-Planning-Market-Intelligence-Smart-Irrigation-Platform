export type PageKey =
  | "dashboard"
  | "sensors"
  | "pump"
  | "market"
  | "analytics"
  | "crops"
  | "assistant"
  | "resources"
  | "alerts"
  | "reports"
  | "settings";

export interface AuthSession {
  uid: string;
  email: string;
  displayName: string;
  mode: "firebase" | "demo_offline";
}

export interface FarmProfile {
  farm_id: string;
  owner_uid: string;
  farm_name: string;
  location: string;
  preferred_market: string;
  state: string;
  area_hectares: number;
  soil_type: string;
  current_crop: string;
  water_availability: "Low" | "Medium" | "High";
  water_tank_liters: number;
  moisture_min_threshold: number;
  moisture_target: number;
  temp_max_threshold: number;
  ph_min_threshold: number;
  ph_max_threshold: number;
  simulation_enabled: boolean;
  esp32_device_id: string;
}

export interface SensorReading {
  id: string;
  farm_id: string;
  device_id: string;
  soil_moisture: number;
  temperature: number;
  humidity: number;
  soil_ph: number;
  light_intensity?: number | null;
  nitrogen: number;
  phosphorus: number;
  potassium: number;
  rainfall_mm: number;
  source: string;
  data_type: "measured" | "simulated" | string;
  recorded_at: string;
}

export interface ConnectionStatus {
  connected: boolean;
  mode: string;
  status_label: string;
  seconds_since_last_reading: number | null;
  device_id?: string;
}

export interface PumpControlState {
  farm_id: string;
  mode: "auto" | "manual";
  pump_on: boolean;
  is_simulated: boolean;
  hardware_connected: boolean;
  safety_authorized: boolean;
  emergency_stop: boolean;
  max_runtime_minutes: number;
  active_run_id: string | null;
  pump_started_at: string | null;
  last_reason: string;
  updated_at: string;
}

export interface IrrigationEvent {
  id: string;
  farm_id: string;
  mode: string;
  trigger_source: string;
  action: string;
  pump_mode: "simulated" | "hardware" | string;
  safety_authorized: boolean;
  duration_minutes: number;
  estimated_water_liters: number;
  moisture_before: number;
  moisture_after: number | null;
  status: string;
  notes: string;
  started_at: string;
  ended_at: string | null;
}

export interface MarketPriceRecord {
  vegetable: string;
  commodity_raw: string;
  min_price_quintal: number;
  max_price_quintal: number;
  modal_price_quintal: number;
  market_name: string;
  district: string;
  state: string;
  arrival_date: string;
  source: string;
  is_live: boolean;
}

export interface MarketPricesResponse {
  is_live: boolean;
  status_note: string;
  state: string;
  selected_market: string;
  last_updated_date: string;
  available_markets: string[];
  available_vegetables: string[];
  prices: MarketPriceRecord[];
}

export interface MarketComparisonRow {
  vegetable: string;
  latest_modal_price: number;
  min_price_period: number;
  max_price_period: number;
  avg_modal_price: number;
  pct_change: number;
  direction: "increasing" | "decreasing" | "stable" | string;
  latest_date: string;
  is_live: boolean;
}

export interface MarketAnalyticsResponse {
  selected_vegetable: string;
  market: string;
  period: string;
  days: number;
  series: Array<{ label: string; modal_price: number; min_price: number; max_price: number }>;
  comparison: MarketComparisonRow[];
  highest_priced: MarketComparisonRow | null;
  lowest_priced: MarketComparisonRow | null;
  data_note: string;
}

export interface PricePredictionResponse {
  vegetable: string;
  market_name: string;
  sufficient_history: boolean;
  history_points_used: number;
  latest_modal_price: number | null;
  latest_date: string | null;
  trend_direction: string;
  model_name: string;
  confidence_r2: number | null;
  mae_rupees: number | null;
  horizons: Array<{
    horizon_days: number;
    predicted_modal_price: number;
    lower_bound_price: number;
    upper_bound_price: number;
    pct_change_from_latest: number;
  }>;
  disclaimer: string;
}

export interface VegetableRecommendationDetail {
  vegetable: string;
  agricultural_suitability_score: number;
  current_modal_price_quintal: number;
  price_source_is_live: boolean;
  price_last_updated: string;
  historical_price_trend: string;
  trend_pct_30d: number;
  estimated_cultivation_cost_inr: number;
  expected_yield_quintals: number;
  estimated_revenue_inr: number;
  estimated_profit_inr: number;
  water_requirement_level: string;
  water_requirement_liters_cycle: number;
  estimated_harvest_days: number;
  combined_score: number;
  explanation: string;
}

export interface CropSelectionResponse {
  decision_id?: string;
  farm_id: string;
  location: string;
  market_name: string;
  best_vegetable: VegetableRecommendationDetail;
  alternatives: VegetableRecommendationDetail[];
  estimate_disclaimer?: string;
  created_at: string;
}

export interface AlertRecord {
  id: string;
  farm_id: string;
  alert_type: string;
  severity: string;
  title: string;
  message: string;
  metric_name: string;
  metric_value: number;
  threshold_value: number;
  is_acknowledged: boolean;
  created_at: string;
  acknowledged_at: string | null;
}

export interface ResourceOptimizationReport {
  farm_id: string;
  current_crop: string;
  area_hectares: number;
  soil_condition: string;
  water_consumption_liters: number;
  water_saved_vs_flood_liters: number;
  irrigation_frequency: number;
  pump_operating_minutes: number;
  water_tank_liters: number;
  sensor_samples_logged: number;
  fertilizer_requirements: Array<{
    nutrient: string;
    current_mg_kg: number;
    target_mg_kg: number;
    status: string;
    estimated_product: string;
    estimated_farm_dosage_kg: number;
    organic_alternative: string;
    data_label: string;
  }>;
  ai_suggestions: string[];
  transparency_note: string;
}

export interface DashboardOverview {
  farm: FarmProfile;
  latest_sensor: SensorReading | null;
  sensor_history: SensorReading[];
  connection_status: ConnectionStatus;
  pump: PumpControlState;
  irrigation_history: IrrigationEvent[];
  market_summary: MarketPricesResponse;
  latest_ai_recommendation: CropSelectionResponse | null;
  active_alerts: AlertRecord[];
  resource_metrics: {
    water_consumption_liters: number;
    water_saved_liters: number;
    irrigation_frequency: number;
    pump_operating_minutes: number;
  };
  firebase_connected: boolean;
}
