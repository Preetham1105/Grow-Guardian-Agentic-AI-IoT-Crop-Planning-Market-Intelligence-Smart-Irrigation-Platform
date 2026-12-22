export type NavPageId =
  | "dashboard"
  | "environment"
  | "irrigation"
  | "market"
  | "analytics"
  | "advisor"
  | "assistant"
  | "growth"
  | "optimization"
  | "weather"
  | "alerts"
  | "reports"
  | "settings";

export type LanguageCode = "en" | "kn" | "hi" | "ta" | "te" | "ml";

export interface SensorReading {
  id: number;
  device_id: string;
  soil_moisture: number;
  temperature: number;
  humidity: number;
  soil_ph: number;
  water_availability_pct: number;
  data_source: "simulated" | "actual_hardware";
  is_simulated: boolean;
  pump_active: boolean;
  pump_command: boolean;
  effective_pump_command?: boolean;
  duration_sec: number;
  effective_duration_sec?: number;
  ai_summary: string;
  created_at: string;
}

export interface ConnectivityStatus {
  status: "online" | "stale" | "offline";
  seconds_since_sync: number | null;
  label: string;
}

export interface PumpControlState {
  control_mode: "auto" | "manual" | "human_approval";
  agent_mode: "auto" | "human_approval";
  manual_pump_on: boolean;
  manual_duration_sec: number;
  active_pump_on: boolean;
  active_duration_sec: number;
  remaining_sec: number;
  elapsed_sec: number;
  flow_rate_lps: number;
  water_dispensed_liters: number;
  pump_started_at: string | null;
  trigger_source: string;
  emergency_stop: boolean;
  pending_approval: boolean;
  pending_duration_sec: number;
  pending_reason: string | null;
  selected_crop: string;
  moisture_trigger_pct: number;
  moisture_target_pct: number;
  max_runtime_safety_sec: number;
  hardware_authorized: boolean;
  updated_by?: string;
  updated_at: string;
}

export interface IrrigationCycleItem {
  id: number;
  device_id: string;
  trigger_source: string;
  target_duration_sec: number;
  actual_duration_sec: number;
  water_dispensed_liters: number;
  status: string;
  started_at: string;
  ended_at: string;
}

export interface IrrigationStatusResponse {
  pump_control: PumpControlState;
  total_cycles: number;
  total_water_liters: number;
  today_water_liters: number;
  last_irrigation_time: string | null;
  history: IrrigationCycleItem[];
  daily_series: Array<{
    date: string;
    liters: number;
    cycles: number;
  }>;
}

export interface FarmSettings {
  farm_name: string;
  farmer_name: string;
  location: string;
  state: string;
  district: string;
  market: string;
  selected_crop: string;
  moisture_trigger_pct: number;
  moisture_target_pct: number;
  max_runtime_safety_sec: number;
  hardware_authorized: boolean;
  water_availability_pct: number;
  tank_capacity_liters: number;
  latitude?: number;
  longitude?: number;
  simulation_mode: boolean;
  sensor_interval_sec: number;
  updated_at?: string;
}

export interface FirebaseConfigInfo {
  configured: boolean;
  firebase_db_url: string;
  has_auth_token: boolean;
  storage_mode: "firebase_and_sqlite" | "sqlite_local";
}

export interface SdgMetrics {
  water_saved_percent: number;
  water_saved_liters: number;
  fertilizer_reduction_percent: number;
  rain_delay_events: number;
  optimal_hold_events: number;
  completed_cycles: number;
  total_dispensed_liters: number;
}

export type WeatherIconKey =
  | "sunny"
  | "partly_cloudy"
  | "cloudy"
  | "rainy"
  | "thunderstorm"
  | "windy";

export interface HourlyForecastPoint {
  time: string;
  iso_time?: string;
  hours_ahead?: number;
  temp_c: number;
  humidity: number;
  rain_prob: number;
  rain_mm: number;
  wind_kmh: number;
  uv_index?: number;
  weather_code?: number;
  condition?: string;
  icon?: WeatherIconKey;
  is_forecast?: boolean;
}

export interface DailyForecastPoint {
  date: string;
  day_name: string;
  temp_max_c: number;
  temp_min_c: number;
  precipitation_mm: number;
  rain_probability_max_pct: number;
  wind_speed_max_kmh: number;
  uv_index_max: number;
  weather_code?: number;
  condition: string;
  icon: WeatherIconKey;
  is_forecast?: boolean;
}

export interface WeatherAlertNotice {
  severity: "critical" | "warning" | "info";
  category?: string;
  title: string;
  message: string;
}

export interface GeocodingLocationResult {
  id?: number;
  name: string;
  admin1: string;
  country: string;
  country_code: string;
  latitude: number;
  longitude: number;
  timezone?: string;
  display_name: string;
}

export interface WeatherForecast {
  status?: string;
  available?: boolean;
  error?: string | null;
  location: string;
  latitude?: number | null;
  longitude?: number | null;
  source: string;
  provider?: string;
  attribution?: string;
  attribution_url?: string;
  is_simulated_scenario?: boolean;
  measurement_note?: string;
  scenario: string;
  fetched_at?: string;
  current: {
    temp_c: number;
    feels_like_c?: number;
    humidity_percent: number;
    rainfall_mm?: number;
    rain_mm_now?: number;
    rain_probability_percent?: number;
    wind_speed_kmh?: number;
    max_temp_c?: number;
    min_temp_c?: number;
    uv_index?: number;
    uv_category?: string;
    weather_code?: number;
    condition: string;
    icon?: WeatherIconKey;
    description?: string;
    is_forecast?: boolean;
  } | null;
  forecast_24h: {
    rain_probability_percent: number;
    expected_rain_mm: number;
    max_temp_c?: number;
    min_temp_c?: number;
    max_wind_kmh?: number;
    summary: string;
    hourly?: HourlyForecastPoint[];
    is_forecast?: boolean;
  } | null;
  hourly?: HourlyForecastPoint[];
  daily?: DailyForecastPoint[];
  alerts?: WeatherAlertNotice[];
}

export interface LatestSensorsResponse {
  has_data: boolean;
  latest: SensorReading | null;
  previous: SensorReading | null;
  connectivity: ConnectivityStatus;
  water_tank_liters: number;
  tank_capacity_liters: number;
  devices: string[];
  total_readings: number;
  pump_control: PumpControlState;
  sdg_metrics: SdgMetrics;
  farm: FarmSettings;
  firebase: FirebaseConfigInfo;
}

export interface MandiCommoditySummary {
  commodity: string;
  markets: number;
  lowest_modal_price: number;
  highest_modal_price: number;
  lowest_price_per_kg: number;
  highest_price_per_kg: number;
  reporting_date: string;
}

export interface MandiPriceRecord {
  commodity: string;
  state: string;
  district: string;
  market: string;
  variety: string;
  grade: string;
  min_price: number | null;
  max_price: number | null;
  modal_price: number;
  price_per_quintal: number;
  price_per_kg: number;
  min_price_per_kg: number | null;
  max_price_per_kg: number | null;
  reporting_date: string;
  retrieved_at: string;
}

export interface VegetableCardData {
  vegetable: string;
  state: string;
  district: string;
  market: string;
  variety: string;
  min_price: number;
  max_price: number;
  modal_price: number;
  price_per_quintal: number;
  price_per_kg: number;
  reporting_date: string;
  retrieved_at: string;
  markets_count: number;
  change_percent: number | null;
  trend: "up" | "down" | "flat";
  records: MandiPriceRecord[];
}

export interface DailySeriesPoint {
  date: string;
  modal_price: number;
  min_price: number;
  max_price: number;
  price_per_kg: number;
  markets_reporting: number;
  is_forecast: boolean;
}

export interface MandiAnalyticsResponse {
  status: string;
  commodity: string;
  state: string;
  district: string | null;
  market: string | null;
  requested_days: number;
  retrieved_at: string;
  error: string | null;
  available_days: number;
  latest_date: string | null;
  latest_modal_price: number | null;
  latest_price_per_kg: number | null;
  previous_modal_price: number | null;
  change_quintal: number | null;
  change_per_kg: number | null;
  change_percent: number | null;
  direction: string;
  avg_7d_quintal: number | null;
  avg_15d_quintal: number | null;
  avg_30d_quintal: number | null;
  volatility_std: number | null;
  daily_series: DailySeriesPoint[];
  market_comparison: Array<{
    market: string;
    district: string;
    modal_price: number;
    min_price: number;
    max_price: number;
    price_per_kg: number;
    reporting_date: string;
  }>;
  forecast: {
    available: boolean;
    is_estimate: boolean;
    model: string;
    training_dates: number;
    daily_slope_quintal?: number;
    projected_direction?: string;
    points: Array<{
      date: string;
      predicted_modal_price: number;
      predicted_price_per_kg: number;
      is_forecast: boolean;
    }>;
    reason: string | null;
    disclaimer: string;
  };
}

export type MarketRiskLevel = "Low" | "Moderate" | "High";

export interface RegionalCropDistributionItem {
  crop_name: string;
  plant_family: string;
  registered_farmers: number;
  share_pct: number;
  status: "Balanced" | "Trending" | "Oversaturated";
  district: string;
  state: string;
  updated_at: string;
}

export interface MarketSaturationAlert {
  crop_name: string;
  share_pct: number;
  registered_farmers: number;
  status: "Oversaturated" | "Watch";
  severity: "critical" | "warning" | "info";
  category: string;
  title: string;
  message: string;
}

export interface RegionalDistributionResponse {
  status: string;
  state: string;
  district: string;
  region_label: string;
  total_registered_farmers: number;
  thresholds: {
    watch_pct: number;
    oversupply_pct: number;
  };
  distribution: RegionalCropDistributionItem[];
  saturation_alerts: MarketSaturationAlert[];
  data_note: string;
}

export interface CropRotationRecord {
  id: number;
  farmer_id: string;
  plot_id: string;
  crop_name: string;
  plant_family: string;
  season: "Kharif" | "Rabi" | "Zaid" | string;
  year: number;
  start_date: string;
  end_date: string;
  yield_notes: string;
  created_at: string;
}

export interface CropRecommendation {
  rank: number;
  is_best_recommendation: boolean;
  vegetable: string;
  plant_family?: string;
  suitability_score: number;
  suitability_tier?: "optimal" | "good" | "fair";
  suitability_label: string;
  crop_tag?: string;
  is_agronomically_suitable: boolean;
  is_fallback?: boolean;
  ml_confidence_pct: number;
  market_risk_level?: MarketRiskLevel;
  market_risk_reason?: string;
  regional_share_pct?: number;
  regional_status?: string;
  is_saturated?: boolean;
  rotation_status?: "beneficial" | "neutral" | "caution";
  rotation_note?: string;
  current_modal_price: number | null;
  price_per_kg: number | null;
  market_name: string;
  district: string;
  district_fallback_to_state: boolean;
  reporting_date: string | null;
  historical_price_trend: string;
  trend_change_percent: number | null;
  market_price_available: boolean;
  estimated_cultivation_cost_inr: number;
  cultivation_area_acres?: number;
  expected_yield_kg_acre: number;
  estimated_total_yield_kg?: number;
  expected_yield_label: string;
  estimated_revenue_inr: number | null;
  estimated_profit_inr: number | null;
  water_requirement_level: string;
  water_liters_acre_day: number;
  estimated_total_water_l_day?: number;
  expected_harvest_period: string;
  target_npk_kg_ha: { n: number; p: number; k: number };
  measured_soil_nutrients_status: string;
  explanation: string;
}

export interface CropRecommendResponse {
  status: string;
  state: string;
  district_requested: string | null;
  location_note: string;
  farm_conditions_used: {
    soil_moisture_pct: number;
    temperature_c: number;
    humidity_pct: number;
    soil_ph: number;
    water_availability_pct: number;
    rainfall_24h_mm: number;
    soil_type?: string;
    cultivation_area_acres?: number;
    soil_npk_measured: string;
  };
  weather_context_used?: {
    condition: string;
    expected_rainfall_mm: number;
    rain_probability_pct: number;
    wind_speed_kmh: number;
    forecast_max_temp_c: number | null;
    forecast_min_temp_c: number | null;
  };
  regional_distribution?: RegionalDistributionResponse;
  saturation_alerts?: MarketSaturationAlert[];
  rotation_context?: {
    farmer_id: string;
    previous_crop: string | null;
    previous_family: string | null;
    records_count: number;
  };
  ml_engine: string;
  economics_disclaimer: string;
  mandi_api_status: string;
  recommendations: CropRecommendation[];
}

export interface CropActivityItem {
  id: number;
  lifecycle_id: number;
  activity_type: "irrigation" | "fertilizer" | "inspection" | "harvest";
  title: string;
  details: string;
  quantity: number;
  unit: string;
  created_at: string;
}

export interface CropLifecycleItem {
  id: number;
  crop_name: string;
  variety: string;
  area_acres: number;
  soil_type: string;
  planting_date: string;
  expected_harvest_date: string;
  current_stage_index: number;
  current_stage_name: string;
  progress_pct: number;
  status: string;
  notes: string;
  created_at: string;
  updated_at: string;
  activities: CropActivityItem[];
}

export interface ResourceOptimizationSummary {
  status: string;
  generated_at: string;
  water_usage: {
    daily_liters: number;
    weekly_liters: number;
    monthly_liters: number;
    irrigation_frequency_7d: number;
    pump_operating_hours: number;
    estimated_water_saved_liters: number;
    water_efficiency_pct: number;
  };
  fertilizer_usage: {
    logged_applications: number;
    total_applied_kg: number;
    estimated_reduction_pct: number;
  };
  daily_series: Array<{
    date: string;
    liters: number;
    cycles: number;
  }>;
  ai_suggestions: string[];
}

export interface AgentChatResponse {
  status: string;
  reply: string;
  engine_mode: string;
  language: LanguageCode;
  tools_used: string[];
  tool_evidence?: Record<string, unknown>;
}

export interface AlertItem {
  id: number;
  device_id: string;
  severity: "critical" | "warning" | "info";
  category: string;
  title: string;
  message: string;
  acknowledged: boolean;
  created_at: string;
}

export interface DecisionEventItem {
  id: number;
  device_id: string;
  event_type: string;
  title: string;
  reason: string;
  soil_moisture: number | null;
  temperature: number | null;
  rain_prob: number | null;
  duration_sec: number;
  water_liters: number;
  created_at: string;
}
