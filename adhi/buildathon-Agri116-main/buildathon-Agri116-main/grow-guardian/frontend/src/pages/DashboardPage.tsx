import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Droplets,
  FlaskConical,
  Power,
  RefreshCw,
  ShoppingBasket,
  Sprout,
  Thermometer,
  Waves,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import type { DashboardOverview, PageKey } from "../types/growGuardian";

interface DashboardPageProps {
  onNavigate: (page: PageKey) => void;
}

export function DashboardPage({ onNavigate }: DashboardPageProps) {
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [ticking, setTicking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const ov = await api.getOverview("farm-mandya-01");
      setData(ov);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load Grow Guardian dashboard.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 12000);
    return () => clearInterval(t);
  }, []);

  const handleTick = async () => {
    setTicking(true);
    try {
      await api.simulateTick("farm-mandya-01");
      await load();
    } finally {
      setTicking(false);
    }
  };

  if (loading && !data) {
    return <div className="p-6 text-sm text-emerald-900">Loading Grow Guardian telemetry & market intelligence...</div>;
  }

  if (!data) {
    return <div className="gg-card p-6 text-sm text-red-700">{error || "Failed to load dashboard."}</div>;
  }

  const { farm, latest_sensor: s, sensor_history, pump, irrigation_history, market_summary, latest_ai_recommendation: aiRec, active_alerts, resource_metrics } = data;
  const readingLabel = s?.data_type === "measured" ? "Measured" : "Simulated";

  const sensorChart = sensor_history.map((r) => ({
    time: new Date(r.recorded_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    moisture: r.soil_moisture,
    temperature: r.temperature,
  }));

  const priceChart = market_summary.prices.slice(0, 8).map((p) => ({
    name: p.vegetable,
    Modal: p.modal_price_quintal,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-emerald-950">{farm.farm_name}</h1>
          <p className="text-xs text-slate-600">
            {farm.location} · Active Crop: <strong className="text-emerald-800">{farm.current_crop}</strong> ·
            Preferred Market: <strong>{farm.preferred_market}</strong>
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {farm.simulation_enabled && (
            <button
              type="button"
              onClick={handleTick}
              disabled={ticking}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border border-emerald-200 bg-white hover:bg-emerald-50 text-xs font-semibold text-emerald-900 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${ticking ? "animate-spin" : ""}`} /> Simulate Sensor Tick
            </button>
          )}
          <button
            type="button"
            onClick={() => onNavigate("crops")}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
          >
            <Bot className="h-4 w-4" /> AI Crop Planner
          </button>
        </div>
      </div>

      {/* Top Sensor & Status Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        <div className="gg-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Soil Moisture</span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">
              {readingLabel}
            </span>
          </div>
          <p className="text-2xl font-bold text-emerald-950 mt-2 flex items-center gap-1.5">
            <Droplets className="h-5 w-5 text-emerald-600" />
            {s ? `${s.soil_moisture}%` : "--"}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">Min: {farm.moisture_min_threshold}% · Target: {farm.moisture_target}%</p>
        </div>

        <div className="gg-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Temperature</span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">
              {readingLabel}
            </span>
          </div>
          <p className="text-2xl font-bold text-slate-900 mt-2 flex items-center gap-1.5">
            <Thermometer className="h-5 w-5 text-amber-600" />
            {s ? `${s.temperature}°C` : "--"}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">Humidity: {s ? `${s.humidity}%` : "--"}</p>
        </div>

        <div className="gg-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Soil pH</span>
            <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px] font-semibold">
              {readingLabel}
            </span>
          </div>
          <p className="text-2xl font-bold text-slate-900 mt-2 flex items-center gap-1.5">
            <FlaskConical className="h-5 w-5 text-emerald-700" />
            {s ? s.soil_ph.toFixed(2) : "--"}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">
            Safe: {farm.ph_min_threshold}–{farm.ph_max_threshold}
          </p>
        </div>

        <div className="gg-card p-4">
          <div className="flex items-center justify-between text-xs text-slate-500">
            <span>Water Pump</span>
            <span className="px-2 py-0.5 rounded-full bg-teal-100 text-teal-800 text-[10px] font-semibold">
              {pump.is_simulated ? "Simulated" : "Hardware"}
            </span>
          </div>
          <p className="text-xl font-bold text-slate-900 mt-2 flex items-center gap-1.5">
            <Power className={`h-5 w-5 ${pump.pump_on ? "text-sky-600" : "text-slate-400"}`} />
            {pump.pump_on ? "ON" : "OFF"}
          </p>
          <p className="text-[11px] text-slate-600 mt-1 uppercase font-semibold">
            Mode: {pump.mode}
          </p>
        </div>

        <div className="gg-card p-4">
          <span className="text-xs text-slate-500">Water Consumed</span>
          <p className="text-xl font-bold text-slate-900 mt-2 flex items-center gap-1.5">
            <Waves className="h-5 w-5 text-sky-600" />
            {resource_metrics.water_consumption_liters.toLocaleString()} L
          </p>
          <p className="text-[11px] text-emerald-700 font-semibold mt-1">
            Est. Saved: {resource_metrics.water_saved_liters.toLocaleString()} L
          </p>
        </div>

        <div className="gg-card p-4">
          <span className="text-xs text-slate-500">AI Crop Top Pick</span>
          <p className="text-xl font-bold text-emerald-800 mt-2 flex items-center gap-1.5">
            <Sprout className="h-5 w-5 text-emerald-600" />
            {aiRec?.best_vegetable?.vegetable || farm.current_crop}
          </p>
          <p className="text-[11px] text-slate-500 mt-1">
            {aiRec?.best_vegetable
              ? `${aiRec.best_vegetable.agricultural_suitability_score}% fit · Est. ₹${aiRec.best_vegetable.estimated_profit_inr.toLocaleString()}`
              : "Click AI Crop Planner"}
          </p>
        </div>
      </div>

      {/* Soil Moisture & Temperature Graphs */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="gg-card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-sm text-slate-900">Soil Moisture Trend (%)</h2>
            <button
              type="button"
              onClick={() => onNavigate("sensors")}
              className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
            >
              Sensor Console →
            </button>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={sensorChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area type="monotone" dataKey="moisture" name="Moisture %" stroke="#15803d" fill="#bbf7d0" strokeWidth={2} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="gg-card p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="font-semibold text-sm text-slate-900">Field Temperature Trend (°C)</h2>
            <span className="text-[11px] text-slate-500">{readingLabel} stream</span>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={sensorChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="temperature" name="Temp °C" stroke="#d97706" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Vegetable Market Prices Comparison + AI Recommendation */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="gg-card p-5 lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <div>
              <h2 className="font-semibold text-sm text-slate-900 flex items-center gap-1.5">
                <ShoppingBasket className="h-4 w-4 text-emerald-700" />
                Karnataka Vegetable Prices ({market_summary.selected_market})
              </h2>
              <p className="text-[11px] text-slate-500">
                {market_summary.is_live
                  ? "Live Agmarknet Feed"
                  : `Cached/Reference Data (Updated ${market_summary.last_updated_date})`}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("market")}
              className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
            >
              Market Intelligence →
            </button>
          </div>
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={priceChart}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="Modal" name="Modal Price (₹/Quintal)" fill="#15803d" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="space-y-4">
          <div className="gg-card p-4 space-y-2">
            <h3 className="text-xs font-bold uppercase tracking-wider text-emerald-800">
              AI Recommendation Summary
            </h3>
            {aiRec?.best_vegetable ? (
              <div className="text-xs space-y-1.5">
                <p className="text-sm font-bold text-slate-900">
                  Best Crop: {aiRec.best_vegetable.vegetable}
                </p>
                <p className="text-slate-600">{aiRec.best_vegetable.explanation}</p>
                <p className="text-[11px] text-amber-800 font-medium">
                  Estimated profit & yield — subject to market variation.
                </p>
              </div>
            ) : (
              <p className="text-xs text-slate-500">Run AI Crop Selection for full profit analysis.</p>
            )}
          </div>

          <div className="gg-card p-4 space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-amber-700 flex items-center gap-1">
                <AlertTriangle className="h-3.5 w-3.5" /> Recent Alerts ({active_alerts.length})
              </h3>
              <button
                type="button"
                onClick={() => onNavigate("alerts")}
                className="text-[11px] font-semibold text-emerald-700 hover:underline cursor-pointer"
              >
                All →
              </button>
            </div>
            {active_alerts.length === 0 ? (
              <p className="text-xs text-emerald-700">No active alerts.</p>
            ) : (
              <ul className="space-y-1.5 text-xs">
                {active_alerts.slice(0, 3).map((a) => (
                  <li key={a.id} className="rounded-lg bg-amber-50 border border-amber-200 px-2.5 py-1.5">
                    <p className="font-semibold text-amber-900">{a.title}</p>
                    <p className="text-slate-600 truncate">{a.message}</p>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>

      {/* Recent Irrigation History */}
      <div className="gg-card p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="font-semibold text-sm text-slate-900">Recent Irrigation History</h2>
          <button
            type="button"
            onClick={() => onNavigate("pump")}
            className="text-xs font-semibold text-emerald-700 hover:underline cursor-pointer"
          >
            Smart Pump Controls →
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-emerald-50 text-emerald-950">
              <tr>
                <th className="p-2.5">Started</th>
                <th className="p-2.5">Mode / Type</th>
                <th className="p-2.5">Status</th>
                <th className="p-2.5">Duration</th>
                <th className="p-2.5">Est. Water</th>
                <th className="p-2.5">Moisture</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {irrigation_history.slice(0, 5).map((ev) => (
                <tr key={ev.id}>
                  <td className="p-2.5">{new Date(ev.started_at).toLocaleString()}</td>
                  <td className="p-2.5">
                    {ev.mode} ({ev.pump_mode})
                  </td>
                  <td className="p-2.5 font-semibold">{ev.status}</td>
                  <td className="p-2.5">{ev.duration_minutes} min</td>
                  <td className="p-2.5">{ev.estimated_water_liters} L</td>
                  <td className="p-2.5">
                    {ev.moisture_before}% → {ev.moisture_after ?? "--"}%
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
