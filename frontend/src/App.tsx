import React, { useCallback, useEffect, useState } from "react";
import { ArrowRight, Award, Bot, Store, TrendingUp } from "lucide-react";
import Sidebar from "./components/Sidebar";
import TopBar from "./components/TopBar";
import SensorMonitoringSection from "./components/SensorMonitoringSection";
import SmartIrrigationStation from "./components/SmartIrrigationStation";
import MarketIntelligenceView from "./components/MarketIntelligenceView";
import MarketAnalyticsView from "./components/MarketAnalyticsView";
import AICropAdvisorView from "./components/AICropAdvisorView";
import AgriculturalAssistantView from "./components/AgriculturalAssistantView";
import CropGrowthTrackerView from "./components/CropGrowthTrackerView";
import WeatherView from "./components/WeatherView";
import {
  AlertsPage,
  ReportsPage,
  ResourceOptimizationPage,
  SettingsPage,
} from "./components/OperationalPages";
import {
  fetchAlerts,
  fetchCropRecommendations,
  fetchDecisionLog,
  fetchIrrigationStatus,
  fetchLatestSensors,
  fetchSensorHistory,
  fetchVegetableCards,
  fetchWeather,
  formatClock,
  ingestSimulatedSensorReading,
  postIrrigationMode,
  postManualIrrigation,
  postPumpAction,
  simulateScenario,
} from "./services/api";
import type {
  AlertItem,
  ConnectivityStatus,
  CropRecommendation,
  DecisionEventItem,
  FarmSettings,
  IrrigationCycleItem,
  LanguageCode,
  NavPageId,
  PumpControlState,
  SdgMetrics,
  SensorReading,
  VegetableCardData,
  WeatherForecast,
} from "./types/growGuardian";

const DEFAULT_FARM: FarmSettings = {
  farm_name: "Mandya Polyhouse Plot #1",
  farmer_name: "Ravi Kumar",
  location: "Mandya, Karnataka",
  state: "Karnataka",
  district: "Mandya",
  market: "Mandya APMC",
  selected_crop: "Tomato",
  moisture_trigger_pct: 45,
  moisture_target_pct: 68,
  max_runtime_safety_sec: 900,
  hardware_authorized: false,
  water_availability_pct: 78,
  tank_capacity_liters: 5000,
  simulation_mode: false,
  sensor_interval_sec: 5,
};

const DEFAULT_PUMP: PumpControlState = {
  control_mode: "auto",
  agent_mode: "auto",
  manual_pump_on: false,
  manual_duration_sec: 300,
  active_pump_on: false,
  active_duration_sec: 0,
  remaining_sec: 0,
  elapsed_sec: 0,
  flow_rate_lps: 1.5,
  water_dispensed_liters: 0,
  pump_started_at: null,
  trigger_source: "auto_ai",
  emergency_stop: false,
  pending_approval: false,
  pending_duration_sec: 0,
  pending_reason: null,
  selected_crop: "Tomato",
  moisture_trigger_pct: 45,
  moisture_target_pct: 68,
  max_runtime_safety_sec: 900,
  hardware_authorized: false,
  updated_at: "",
};

const DEFAULT_SDG: SdgMetrics = {
  water_saved_percent: 28,
  water_saved_liters: 1250,
  fertilizer_reduction_percent: 22,
  rain_delay_events: 0,
  optimal_hold_events: 0,
  completed_cycles: 0,
  total_dispensed_liters: 0,
};

export default function App() {
  const [activePage, setActivePage] = useState<NavPageId>("dashboard");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [language, setLanguage] = useState<LanguageCode>("en");
  const [darkMode, setDarkMode] = useState<boolean>(
    () => typeof window !== "undefined" && window.localStorage.getItem("gg_dark_mode") === "1"
  );
  const [rangeWindow, setRangeWindow] = useState<"24h" | "7d" | "30d">("24h");

  const [backendOnline, setBackendOnline] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);

  const [latestSensor, setLatestSensor] = useState<SensorReading | null>(null);
  const [previousSensor, setPreviousSensor] = useState<SensorReading | null>(null);
  const [history, setHistory] = useState<SensorReading[]>([]);
  const [connectivity, setConnectivity] = useState<ConnectivityStatus>({
    status: "offline",
    seconds_since_sync: null,
    label: "Connecting",
  });
  const [waterTankLiters, setWaterTankLiters] = useState(3900);
  const [tankCapacityLiters, setTankCapacityLiters] = useState(5000);
  const [farm, setFarm] = useState<FarmSettings>(DEFAULT_FARM);
  const [storageMode, setStorageMode] = useState("sqlite_local");
  const [pumpControl, setPumpControl] = useState<PumpControlState>(DEFAULT_PUMP);
  const [cycles, setCycles] = useState<IrrigationCycleItem[]>([]);
  const [lastIrrigationTime, setLastIrrigationTime] = useState<string | null>(null);
  const [irrDailySeries, setIrrDailySeries] = useState<Array<{ date: string; liters: number; cycles: number }>>([]);
  const [todayWaterLiters, setTodayWaterLiters] = useState(0);
  const [sdgMetrics, setSdgMetrics] = useState<SdgMetrics>(DEFAULT_SDG);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [decisionEvents, setDecisionEvents] = useState<DecisionEventItem[]>([]);
  const [weather, setWeather] = useState<WeatherForecast | null>(null);

  const [marketPreviewCards, setMarketPreviewCards] = useState<VegetableCardData[]>([]);
  const [topCropRec, setTopCropRec] = useState<CropRecommendation | null>(null);
  const [analyticsCommodity, setAnalyticsCommodity] = useState("Tomato");

  const [remainingSec, setRemainingSec] = useState(0);
  const [dispensedLiters, setDispensedLiters] = useState(0);

  useEffect(() => {
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("gg-dark", darkMode);
      window.localStorage.setItem("gg_dark_mode", darkMode ? "1" : "0");
    }
  }, [darkMode]);

  const syncLiveCore = useCallback(async () => {
    try {
      const [sensorsRes, histRes, irrRes, alertsRes, logRes, weatherRes] = await Promise.all([
        fetchLatestSensors(),
        fetchSensorHistory(60, "", rangeWindow),
        fetchIrrigationStatus(20),
        fetchAlerts(),
        fetchDecisionLog(15),
        fetchWeather(),
      ]);
      setBackendOnline(true);
      setLatestSensor(sensorsRes.latest);
      setPreviousSensor(sensorsRes.previous);
      setConnectivity(sensorsRes.connectivity);
      setWaterTankLiters(sensorsRes.water_tank_liters);
      setTankCapacityLiters(sensorsRes.tank_capacity_liters);
      setFarm(sensorsRes.farm);
      setStorageMode(sensorsRes.firebase?.storage_mode || "sqlite_local");
      setHistory(histRes.readings || []);
      setPumpControl(irrRes.pump_control);
      setCycles(irrRes.history || []);
      setLastIrrigationTime(irrRes.last_irrigation_time || null);
      setIrrDailySeries(irrRes.daily_series || []);
      setTodayWaterLiters(irrRes.today_water_liters || 0);
      setRemainingSec(irrRes.pump_control.remaining_sec || 0);
      setDispensedLiters(irrRes.pump_control.water_dispensed_liters || 0);
      setSdgMetrics(sensorsRes.sdg_metrics || DEFAULT_SDG);
      setAlerts(alertsRes.alerts || []);
      setUnreadAlerts(alertsRes.unread_count || 0);
      setDecisionEvents(logRes.events || []);
      setWeather(weatherRes);
    } catch {
      setBackendOnline(false);
    }
  }, [rangeWindow]);

  const syncMarketAndAdvisorPreview = useCallback(async () => {
    try {
      const [cardsRes, recRes] = await Promise.all([
        fetchVegetableCards({ state: "Karnataka" }),
        fetchCropRecommendations({ state: "Karnataka", include_trends: false }),
      ]);
      if (cardsRes.cards) setMarketPreviewCards(cardsRes.cards.slice(0, 4));
      if (recRes.recommendations?.length) setTopCropRec(recRes.recommendations[0]);
    } catch {
      // Non-fatal while Mandi API warms
    }
  }, []);

  useEffect(() => {
    syncLiveCore();
    syncMarketAndAdvisorPreview();
    const timer = window.setInterval(syncLiveCore, 5000);
    return () => window.clearInterval(timer);
  }, [syncLiveCore, syncMarketAndAdvisorPreview]);

  // 1-second live pump countdown ticker
  useEffect(() => {
    const isRunning =
      !pumpControl.emergency_stop &&
      (pumpControl.control_mode === "manual" ? pumpControl.manual_pump_on : pumpControl.active_pump_on);
    if (!isRunning || remainingSec <= 0) return undefined;

    const t = window.setInterval(() => {
      setRemainingSec((prev) => {
        if (prev <= 1) {
          postPumpAction({ action: "complete" }).then(syncLiveCore);
          return 0;
        }
        return prev - 1;
      });
      setDispensedLiters((prev) => Number((prev + (pumpControl.flow_rate_lps || 1.5)).toFixed(1)));
    }, 1000);
    return () => window.clearInterval(t);
  }, [pumpControl, remainingSec, syncLiveCore]);

  const handleManualIrrigation = async (
    action: "pump_on" | "pump_off" | "emergency_stop" | "clear_emergency_stop",
    durationSec = 300
  ) => {
    await postManualIrrigation(action, durationSec);
    await syncLiveCore();
  };

  const handleIrrigationModeChange = async (payload: {
    mode: "auto" | "manual" | "human_approval";
    selected_crop?: string;
    moisture_trigger_pct?: number;
    moisture_target_pct?: number;
    max_runtime_safety_sec?: number;
    hardware_authorized?: boolean;
  }) => {
    await postIrrigationMode(payload);
    await syncLiveCore();
  };

  const handleApprovePending = async () => {
    await postPumpAction({
      action: "approve",
      duration_sec: pumpControl.pending_duration_sec || 300,
    });
    await syncLiveCore();
  };

  const handleSimulateScenario = async (
    scenario: "normal_optimal" | "dry_drought" | "rain_incoming" | "heatwave_stress"
  ) => {
    await simulateScenario(scenario);
    await syncLiveCore();
  };

  const handleDispatchSimulated = async (payload: {
    soil_moisture: number;
    temperature: number;
    humidity: number;
    soil_ph: number;
    water_availability_pct: number;
    is_simulated: boolean;
  }) => {
    await ingestSimulatedSensorReading(payload);
    await syncLiveCore();
  };

  const handleRefresh = async () => {
    setIsRefreshing(true);
    await Promise.all([syncLiveCore(), syncMarketAndAdvisorPreview()]);
    setIsRefreshing(false);
  };

  return (
    <div className="flex min-h-screen bg-[#F7F8F5] text-[#17251D]">
      <Sidebar
        activePage={activePage}
        onSelectPage={setActivePage}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        connectivity={connectivity}
        unreadAlerts={unreadAlerts}
        farmerName={farm.farmer_name}
        farmName={farm.farm_name}
        storageMode={storageMode}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          activePage={activePage}
          onSelectPage={setActivePage}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          backendOnline={backendOnline}
          connectivity={connectivity}
          farmLocation={farm.location || `${farm.district}, ${farm.state}`}
          farmerName={farm.farmer_name}
          simulationMode={Boolean(farm.simulation_mode)}
          darkMode={darkMode}
          onToggleDarkMode={() => setDarkMode((d) => !d)}
          selectedCrop={farm.selected_crop}
          onChangeSelectedCrop={(crop) =>
            handleIrrigationModeChange({ mode: pumpControl.control_mode, selected_crop: crop })
          }
          unreadAlerts={unreadAlerts}
          language={language}
          onChangeLanguage={setLanguage}
          onRefresh={handleRefresh}
          isRefreshing={isRefreshing}
        />

        <main className="mx-auto w-full max-w-[1520px] flex-1 p-4 sm:p-6">
          {/* 1. DASHBOARD OVERVIEW */}
          {activePage === "dashboard" && (
            <div className="space-y-6">
              {/* Dashboard Header */}
              <section className="gg-card p-6">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h2 className="text-xl font-extrabold tracking-tight text-[#0B3022] sm:text-2xl">
                      Real-Time Farm Monitoring &amp; Controls
                    </h2>
                    <p className="mt-1 text-xs text-[#77857B]">
                      {farm.farm_name} &bull; {farm.location} &bull; Focus: Which vegetable to grow based on soil, water &amp; Karnataka Mandi rates
                    </p>
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
                      ESP32: {connectivity.label} ({latestSensor?.is_simulated === false ? "Hardware" : "Simulated"})
                    </span>
                    <span className="gg-badge bg-[#F7F8F5] text-[#17251D] border border-[#E9E8DC]">
                      Mode: {pumpControl.emergency_stop ? "EMERGENCY STOP" : pumpControl.control_mode.toUpperCase()}
                    </span>
                    <span className="gg-badge bg-[#F7F8F5] text-[#77857B] border border-[#E9E8DC]">
                      Sync: {latestSensor ? formatClock(latestSensor.created_at) : "Pending"}
                    </span>
                    {unreadAlerts > 0 && (
                      <button
                        type="button"
                        onClick={() => setActivePage("alerts")}
                        className="gg-badge bg-red-50 text-[#EF4444]"
                      >
                        {unreadAlerts} Active Alert(s)
                      </button>
                    )}
                  </div>
                </div>
              </section>

              {/* 6 Sensor Cards + Charts + Simulator */}
              <SensorMonitoringSection
                latest={latestSensor}
                previous={previousSensor}
                history={history}
                connectivity={connectivity}
                waterTankLiters={waterTankLiters}
                tankCapacityLiters={tankCapacityLiters}
                pumpControl={pumpControl}
                rangeWindow={rangeWindow}
                onChangeRangeWindow={setRangeWindow}
                onSimulateScenario={handleSimulateScenario}
                onDispatchSimulatedReading={handleDispatchSimulated}
              />

              {/* Smart Irrigation Control Station */}
              <SmartIrrigationStation
                pumpControl={pumpControl}
                remainingSec={remainingSec}
                dispensedLiters={dispensedLiters}
                todayWaterLiters={todayWaterLiters}
                lastIrrigationTime={lastIrrigationTime}
                cycles={cycles}
                dailySeries={irrDailySeries}
                weather={weather}
                latestSensor={latestSensor}
                onManualCommand={handleManualIrrigation}
                onModeChange={handleIrrigationModeChange}
                onApprovePending={handleApprovePending}
              />

              {/* Market Snapshots + Top AI Recommendation Overview */}
              <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
                <section className="gg-card p-5 xl:col-span-7">
                  <div className="mb-4 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Store className="h-4 w-4 text-[#276B4E]" />
                      <h3 className="text-base font-bold text-[#17251D]">
                        Live Karnataka Vegetable Market Highlights
                      </h3>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActivePage("market")}
                      className="inline-flex items-center gap-1 text-xs font-semibold text-[#276B4E] hover:underline"
                    >
                      All Markets <ArrowRight className="h-3.5 w-3.5" />
                    </button>
                  </div>

                  {marketPreviewCards.length === 0 ? (
                    <p className="py-6 text-center text-xs text-[#77857B]">
                      Loading real Karnataka Mandi prices...
                    </p>
                  ) : (
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      {marketPreviewCards.map((c) => (
                        <div
                          key={c.vegetable}
                          className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5"
                        >
                          <div className="flex items-center justify-between">
                            <strong className="text-sm text-[#17251D]">{c.vegetable}</strong>
                            <span className="font-mono text-sm font-extrabold text-[#276B4E]">
                              ₹{c.price_per_kg.toFixed(2)}/kg
                            </span>
                          </div>
                          <p className="mt-1 truncate text-[11px] text-[#77857B]">
                            ₹{c.modal_price.toLocaleString()}/qtl &bull; {c.market} ({c.reporting_date})
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </section>

                <section className="gg-card flex flex-col justify-between p-5 xl:col-span-5">
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="gg-badge bg-[#A6D65A] text-[#0B3022]">
                        <Award className="h-3.5 w-3.5" />
                        Top AI Crop Recommendation
                      </span>
                      <button
                        type="button"
                        onClick={() => setActivePage("advisor")}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-[#276B4E] hover:underline"
                      >
                        Full Advisor <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    {topCropRec ? (
                      <div className="mt-3">
                        <div className="flex items-baseline justify-between">
                          <h3 className="text-xl font-extrabold text-[#0B3022]">{topCropRec.vegetable}</h3>
                          <span className="font-mono text-lg font-extrabold text-[#276B4E]">
                            {topCropRec.suitability_score}% Fit
                          </span>
                        </div>
                        <p className="mt-1.5 text-xs leading-relaxed text-[#77857B]">
                          {topCropRec.explanation}
                        </p>
                      </div>
                    ) : (
                      <p className="mt-4 text-xs text-[#77857B]">
                        Evaluating soil suitability &amp; live Mandi rates...
                      </p>
                    )}
                  </div>

                  <div className="mt-4 flex flex-wrap gap-2 border-t border-[#E9E8DC] pt-3">
                    <button
                      type="button"
                      onClick={() => setActivePage("analytics")}
                      className="gg-btn-secondary inline-flex flex-1 items-center justify-center gap-1.5 px-3 py-2 text-xs"
                    >
                      <TrendingUp className="h-3.5 w-3.5" />
                      Price Analytics
                    </button>
                    <button
                      type="button"
                      onClick={() => setActivePage("assistant")}
                      className="gg-btn-primary inline-flex flex-1 items-center justify-center gap-1.5 px-3 py-2 text-xs"
                    >
                      <Bot className="h-3.5 w-3.5" />
                      Ask AI Assistant
                    </button>
                  </div>
                </section>
              </div>
            </div>
          )}

          {/* 2. ENVIRONMENT (SENSOR MONITORING + 4-SENSOR ANALYTICS) */}
          {activePage === "environment" && (
            <SensorMonitoringSection
              latest={latestSensor}
              previous={previousSensor}
              history={history}
              connectivity={connectivity}
              waterTankLiters={waterTankLiters}
              tankCapacityLiters={tankCapacityLiters}
              pumpControl={pumpControl}
              rangeWindow={rangeWindow}
              onChangeRangeWindow={setRangeWindow}
              detailed
              onSimulateScenario={handleSimulateScenario}
              onDispatchSimulatedReading={handleDispatchSimulated}
            />
          )}

          {/* 3. SMART IRRIGATION */}
          {activePage === "irrigation" && (
            <SmartIrrigationStation
              pumpControl={pumpControl}
              remainingSec={remainingSec}
              dispensedLiters={dispensedLiters}
              todayWaterLiters={todayWaterLiters}
              lastIrrigationTime={lastIrrigationTime}
              cycles={cycles}
              dailySeries={irrDailySeries}
              weather={weather}
              latestSensor={latestSensor}
              onManualCommand={handleManualIrrigation}
              onModeChange={handleIrrigationModeChange}
              onApprovePending={handleApprovePending}
              detailed
            />
          )}

          {/* 4. WEATHER */}
          {activePage === "weather" && (
            <WeatherView
              weather={weather}
              farm={farm}
              onUpdateWeather={setWeather}
              onLocationUpdated={() => {
                syncLiveCore();
                syncMarketAndAdvisorPreview();
              }}
            />
          )}

          {/* 5. VEGETABLE MARKET PRICES */}
          {activePage === "market" && (
            <MarketIntelligenceView
              defaultState={farm.state}
              defaultDistrict={farm.district}
              onSelectVegetableForAnalytics={(comm) => {
                setAnalyticsCommodity(comm);
                setActivePage("analytics");
              }}
            />
          )}

          {/* 6. MARKET PRICE ANALYTICS */}
          {activePage === "analytics" && (
            <MarketAnalyticsView
              initialCommodity={analyticsCommodity}
              defaultDistrict={farm.district}
            />
          )}

          {/* 7. AI CROP ADVISOR */}
          {activePage === "advisor" && (
            <AICropAdvisorView
              defaultDistrict={farm.district}
              farmerName={farm.farmer_name}
              farmName={farm.farm_name}
              latestSensor={latestSensor}
              onRefreshAlerts={syncLiveCore}
            />
          )}

          {/* 8. PLANT GROWTH TRACKER */}
          {activePage === "growth" && <CropGrowthTrackerView />}

          {/* 9. AGRICULTURAL AI ASSISTANT */}
          {activePage === "assistant" && (
            <AgriculturalAssistantView language={language} />
          )}

          {/* 10. RESOURCE OPTIMIZATION */}
          {activePage === "optimization" && (
            <ResourceOptimizationPage
              sdgMetrics={sdgMetrics}
              decisionEvents={decisionEvents}
              weather={weather}
            />
          )}

          {/* 11. ALERTS */}
          {activePage === "alerts" && (
            <AlertsPage alerts={alerts} onRefreshAlerts={syncLiveCore} />
          )}

          {/* 12. REPORTS */}
          {activePage === "reports" && <ReportsPage />}

          {/* 13. SETTINGS */}
          {activePage === "settings" && (
            <SettingsPage
              onSaved={syncLiveCore}
              darkMode={darkMode}
              onToggleDarkMode={() => setDarkMode((d) => !d)}
            />
          )}
        </main>
      </div>
    </div>
  );
}
