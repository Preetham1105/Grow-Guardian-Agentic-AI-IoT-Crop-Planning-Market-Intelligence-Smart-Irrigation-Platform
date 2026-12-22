import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CloudRain,
  Droplets,
  FlaskConical,
  RefreshCw,
  Sprout,
  Sun,
  Thermometer,
  Waves,
  Wind,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatCard } from "../components/StatCard";
import { api } from "../lib/api";
import type { FarmOverview, PageKey, SensorReading } from "../types/agri";

interface DashboardPageProps {
  farmId: number;
  onNavigate: (page: PageKey) => void;
}

export function DashboardPage({ farmId, onNavigate }: DashboardPageProps) {
  const [overview, setOverview] = useState<FarmOverview | null>(null);
  const [history, setHistory] = useState<SensorReading[]>([]);
  const [loading, setLoading] = useState(true);
  const [simRunning, setSimRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      setError(null);
      const [ov, hist] = await Promise.all([
        api.getOverview(farmId),
        api.getSensorHistory(farmId, 24),
      ]);
      setOverview(ov);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setLoading(true);
    loadData();
    const timer = setInterval(loadData, 12000);
    return () => clearInterval(timer);
  }, [farmId]);

  const handleSimulateSample = async () => {
    setSimRunning(true);
    try {
      await api.simulateTick(farmId);
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation tick failed.");
    } finally {
      setSimRunning(false);
    }
  };

  if (loading && !overview) {
    return <div className="p-8 text-sm text-emerald-800">Loading real-time farm telemetry...</div>;
  }

  if (!overview) {
    return (
      <div className="agri-card p-6 text-sm text-red-700">
        {error || "Unable to load farm overview."}
      </div>
    );
  }

  const { farm, latest_sensor: s, weather, irrigation_plan: plan, active_alerts: alerts, latest_agent_decision: decision } =
    overview;
  const readingBadge = s?.data_type === "measured" ? "Measured" : "Simulated";

  const chartData = history.map((r) => ({
    time: new Date(r.recorded_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    moisture: r.soil_moisture,
    temp: r.temperature,
    humidity: r.humidity,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-emerald-950">{farm.name}</h1>
          <p className="text-xs sm:text-sm text-slate-600">
            {farm.location_name} · {farm.area_hectares} ha · {farm.soil_type} Soil · Active Crop:{" "}
            <span className="font-semibold capitalize text-emerald-800">{farm.current_crop}</span>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {farm.simulation_enabled && (
            <button
              type="button"
              onClick={handleSimulateSample}
              disabled={simRunning}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-emerald-200 bg-white hover:bg-emerald-50 text-xs font-semibold text-emerald-900 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${simRunning ? "animate-spin" : ""}`} />
              Generate Sensor Tick
            </button>
          )}
          <button
            type="button"
            onClick={() => onNavigate("agent")}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-xs font-semibold text-white cursor-pointer"
          >
            <Bot className="h-4 w-4" /> Ask Agentic AI
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Soil Moisture"
          value={s ? s.soil_moisture.toFixed(1) : "--"}
          unit="%"
          subtitle={`Target ${plan.moisture_target}% · Min ${farm.moisture_min_threshold}%`}
          icon={<Droplets className="h-5 w-5" />}
          badge={readingBadge}
          tone={s && s.soil_moisture < farm.moisture_min_threshold ? "red" : "green"}
        />
        <StatCard
          title="Temperature"
          value={s ? s.temperature.toFixed(1) : "--"}
          unit="°C"
          subtitle={`Humidity ${s ? s.humidity.toFixed(0) : "--"}%`}
          icon={<Thermometer className="h-5 w-5" />}
          badge={readingBadge}
          tone={s && s.temperature > farm.temp_max_threshold ? "amber" : "green"}
        />
        <StatCard
          title="Soil pH & Light"
          value={s ? s.soil_ph.toFixed(2) : "--"}
          unit="pH"
          subtitle={`Light: ${s ? Math.round(s.light_intensity).toLocaleString() : "--"} lux`}
          icon={<Sun className="h-5 w-5" />}
          badge={readingBadge}
          tone={s && (s.soil_ph < farm.ph_min_threshold || s.soil_ph > farm.ph_max_threshold) ? "amber" : "green"}
        />
        <StatCard
          title="Water Reservoir"
          value={Math.round(farm.water_available_liters).toLocaleString()}
          unit="L"
          subtitle={`Capacity ${Math.round(farm.water_tank_capacity_liters).toLocaleString()} L · Pump: ${
            farm.pump_active ? "RUNNING" : "OFF"
          }`}
          icon={<Waves className="h-5 w-5" />}
          badge={farm.pump_active ? "Live" : "Measured"}
          tone={farm.pump_active ? "blue" : "green"}
        />
      </div>

      {/* Charts & Side Cards */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="agri-card p-5 lg:col-span-2">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="font-semibold text-slate-900">Real-Time Moisture & Climate Trend</h2>
              <p className="text-xs text-slate-500">Last {chartData.length} readings ({readingBadge} stream)</p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("sensors")}
              className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
            >
              Open Live Monitor →
            </button>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="moistGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#15803d" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#15803d" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="moisture"
                  name="Soil Moisture (%)"
                  stroke="#15803d"
                  fill="url(#moistGrad)"
                  strokeWidth={2}
                />
                <Area
                  type="monotone"
                  dataKey="temp"
                  name="Temp (°C)"
                  stroke="#d97706"
                  fillOpacity={0}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Status Summary Column */}
        <div className="space-y-4">
          <div className="agri-card p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Smart Irrigation Status
              </span>
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                Estimated Plan
              </span>
            </div>
            <p className="text-sm font-semibold text-slate-900">
              {plan.irrigation_needed
                ? `Recommended: ${plan.recommended_duration_minutes} min (${plan.estimated_water_liters} L)`
                : "No Irrigation Needed Right Now"}
            </p>
            <p className="text-xs text-slate-600">{plan.reason}</p>
            <div className="pt-1 flex items-center justify-between text-xs">
              <span>
                Pump Safety:{" "}
                <strong className={farm.pump_safety_armed ? "text-emerald-700" : "text-slate-700"}>
                  {farm.pump_safety_armed ? "ARMED" : "DISARMED (Safe)"}
                </strong>
              </span>
              <button
                type="button"
                onClick={() => onNavigate("irrigation")}
                className="font-semibold text-emerald-700 hover:underline cursor-pointer"
              >
                Manage →
              </button>
            </div>
          </div>

          <div className="agri-card p-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Local Weather ({weather.fallback_mode ? "Fallback" : weather.provider})
              </span>
              <CloudRain className="h-4 w-4 text-sky-600" />
            </div>
            <div className="flex items-baseline justify-between">
              <span className="text-lg font-bold text-slate-900">
                {weather.temperature_c}°C · {weather.condition}
              </span>
              <span className="text-xs text-slate-600 flex items-center gap-1">
                <Wind className="h-3.5 w-3.5" /> {weather.wind_kmh} km/h
              </span>
            </div>
            <p className="text-xs text-slate-600">{weather.irrigation_advisory}</p>
          </div>
        </div>
      </div>

      {/* Bottom Row: Current Crop / Agent Decision / Alerts */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="agri-card p-4 space-y-2">
          <div className="flex items-center gap-2 text-emerald-800 font-semibold text-sm">
            <Sprout className="h-4 w-4" /> Crop & Soil NPK Snapshot
          </div>
          <p className="text-xs text-slate-600">
            Active Crop: <strong className="capitalize text-slate-900">{farm.current_crop}</strong> · ML Latest Fit:{" "}
            <strong className="capitalize text-emerald-700">
              {decision?.recommended_crop || farm.current_crop}
            </strong>
          </p>
          <div className="grid grid-cols-3 gap-2 pt-1 text-center text-xs">
            <div className="rounded-lg bg-emerald-50 p-2">
              <p className="text-slate-500">N</p>
              <p className="font-bold text-emerald-950">{s ? s.nitrogen : "--"}</p>
            </div>
            <div className="rounded-lg bg-emerald-50 p-2">
              <p className="text-slate-500">P</p>
              <p className="font-bold text-emerald-950">{s ? s.phosphorus : "--"}</p>
            </div>
            <div className="rounded-lg bg-emerald-50 p-2">
              <p className="text-slate-500">K</p>
              <p className="font-bold text-emerald-950">{s ? s.potassium : "--"}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onNavigate("fertilizer")}
            className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 hover:underline pt-1 cursor-pointer"
          >
            <FlaskConical className="h-3.5 w-3.5" /> Run NPK Optimizer →
          </button>
        </div>

        <div className="agri-card p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-emerald-800 font-semibold text-sm">
              <Bot className="h-4 w-4" /> Latest AI Agent Decision
            </span>
            <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 font-medium">
              {decision?.ollama_used ? "Ollama LLM" : "Tool Pipeline"}
            </span>
          </div>
          <p className="text-xs text-slate-600 line-clamp-4 whitespace-pre-line">
            {decision ? decision.summary_reasoning : "No autonomous evaluation logged yet."}
          </p>
          <button
            type="button"
            onClick={() => onNavigate("agent")}
            className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
          >
            Inspect Agent Tools & Chat →
          </button>
        </div>

        <div className="agri-card p-4 space-y-2">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-amber-700 font-semibold text-sm">
              <AlertTriangle className="h-4 w-4" /> Active Field Alerts ({alerts.length})
            </span>
            <button
              type="button"
              onClick={() => onNavigate("alerts")}
              className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
            >
              View All →
            </button>
          </div>
          {alerts.length === 0 ? (
            <p className="text-xs text-emerald-700 bg-emerald-50 rounded-xl p-3">
              All monitored thresholds are healthy.
            </p>
          ) : (
            <ul className="space-y-1.5">
              {alerts.slice(0, 3).map((a) => (
                <li
                  key={a.id}
                  className="text-xs rounded-lg border border-amber-200 bg-amber-50/70 px-2.5 py-1.5"
                >
                  <span className="font-semibold text-amber-900">{a.title}</span>
                  <p className="text-slate-600 truncate">{a.message}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
