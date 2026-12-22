import React, { useMemo, useState } from "react";
import {
  Activity,
  Droplets,
  FlaskConical,
  Power,
  Send,
  Thermometer,
  TrendingDown,
  TrendingUp,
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
import type {
  ConnectivityStatus,
  PumpControlState,
  SensorReading,
} from "../types/growGuardian";
import { formatClock } from "../services/api";

interface SensorMonitoringSectionProps {
  latest: SensorReading | null;
  previous?: SensorReading | null;
  history: SensorReading[];
  connectivity: ConnectivityStatus;
  waterTankLiters: number;
  tankCapacityLiters: number;
  pumpControl: PumpControlState;
  detailed?: boolean;
  rangeWindow?: "24h" | "7d" | "30d";
  onChangeRangeWindow?: (range: "24h" | "7d" | "30d") => void;
  onSimulateScenario: (
    scenario: "normal_optimal" | "dry_drought" | "rain_incoming" | "heatwave_stress"
  ) => void;
  onDispatchSimulatedReading: (payload: {
    soil_moisture: number;
    temperature: number;
    humidity: number;
    soil_ph: number;
    water_availability_pct: number;
    is_simulated: boolean;
  }) => void;
}

function TrendDelta({ current, previous, unit }: { current: number; previous?: number | null; unit: string }) {
  if (previous === null || previous === undefined || !Number.isFinite(previous)) {
    return <span className="text-[11px] text-[#77857B]">Baseline</span>;
  }
  const diff = Number((current - previous).toFixed(2));
  if (Math.abs(diff) < 0.05) {
    return <span className="text-[11px] font-semibold text-[#77857B]">Stable (0{unit})</span>;
  }
  const up = diff > 0;
  return (
    <span
      className={`inline-flex items-center gap-0.5 text-[11px] font-bold ${
        up ? "text-[#276B4E]" : "text-[#F59E0B]"
      }`}
    >
      {up ? <TrendingUp className="h-3 w-3" /> : <TrendingDown className="h-3 w-3" />}
      {up ? "+" : ""}
      {diff}
      {unit}
    </span>
  );
}

export default function SensorMonitoringSection({
  latest,
  previous,
  history,
  connectivity,
  waterTankLiters,
  tankCapacityLiters,
  pumpControl,
  detailed = false,
  rangeWindow = "24h",
  onChangeRangeWindow,
  onSimulateScenario,
  onDispatchSimulatedReading,
}: SensorMonitoringSectionProps) {
  const [simMoisture, setSimMoisture] = useState(36.0);
  const [simTemp, setSimTemp] = useState(29.0);
  const [simHumidity, setSimHumidity] = useState(64.0);
  const [simPh, setSimPh] = useState(6.5);
  const [simWater, setSimWater] = useState(76.0);

  const hasData = Boolean(latest);
  const temp = latest?.temperature ?? 0;
  const humidity = latest?.humidity ?? 0;
  const moisture = latest?.soil_moisture ?? 0;
  const ph = latest?.soil_ph ?? 0;
  const waterPct = latest?.water_availability_pct ?? 0;

  const triggerPct = pumpControl.moisture_trigger_pct || 42;
  const targetPct = pumpControl.moisture_target_pct || 62;

  const chartData = useMemo(
    () =>
      history.map((r) => ({
        time: formatClock(r.created_at),
        moisture: Number(r.soil_moisture),
        temp: Number(r.temperature),
        humidity: Number(r.humidity),
        ph: Number(r.soil_ph),
      })),
    [history]
  );

  return (
    <div className="space-y-5">
      {/* 6 Clean Sensor Monitoring Cards (Temp, Humidity, Moisture, Soil pH, Water Availability, Connection) */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {/* 1. Temperature */}
        <article className="gg-card gg-card-interactive p-5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#77857B]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#EAF3EC] text-[#276B4E]">
                <Thermometer className="h-4 w-4" />
              </span>
              Temperature
            </span>
            <span
              className={`gg-badge ${
                !hasData
                  ? "bg-slate-100 text-slate-600"
                  : temp >= 35
                    ? "bg-amber-50 text-amber-800"
                    : "bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              {!hasData ? "No Sync" : temp >= 35 ? "High Heat" : "Optimal"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-1.5">
              <span className="font-mono text-3xl font-extrabold text-[#17251D] tabular-nums">
                {hasData ? temp.toFixed(1) : "--"}
              </span>
              <span className="text-sm font-semibold text-[#77857B]">°C</span>
            </div>
            {hasData && <TrendDelta current={temp} previous={previous?.temperature} unit="°C" />}
          </div>
          <p className="mt-2 text-xs text-[#77857B]">Normal Range: 18°C – 32°C (DHT22)</p>
        </article>

        {/* 2. Humidity */}
        <article className="gg-card gg-card-interactive p-5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#77857B]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-50 text-[#2563EB]">
                <Wind className="h-4 w-4" />
              </span>
              Humidity
            </span>
            <span
              className={`gg-badge ${
                !hasData
                  ? "bg-slate-100 text-slate-600"
                  : humidity < 35
                    ? "bg-amber-50 text-amber-800"
                    : "bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              {!hasData ? "No Sync" : humidity < 35 ? "Dry Air" : "Good"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-1.5">
              <span className="font-mono text-3xl font-extrabold text-[#17251D] tabular-nums">
                {hasData ? humidity.toFixed(0) : "--"}
              </span>
              <span className="text-sm font-semibold text-[#77857B]">% RH</span>
            </div>
            {hasData && <TrendDelta current={humidity} previous={previous?.humidity} unit="%" />}
          </div>
          <p className="mt-2 text-xs text-[#77857B]">Normal Range: 45% – 80% RH (DHT22)</p>
        </article>

        {/* 3. Soil Moisture */}
        <article className="gg-card gg-card-interactive p-5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#77857B]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#EAF3EC] text-[#276B4E]">
                <Droplets className="h-4 w-4" />
              </span>
              Soil Moisture
            </span>
            <span
              className={`gg-badge ${
                !hasData
                  ? "bg-slate-100 text-slate-600"
                  : moisture < triggerPct
                    ? "bg-amber-50 text-amber-800"
                    : moisture > 78
                      ? "bg-blue-50 text-[#2563EB]"
                      : "bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              {!hasData
                ? "No Sync"
                : moisture < triggerPct
                  ? "Low — Needs Water"
                  : moisture > 78
                    ? "Saturated"
                    : "Optimal"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-1.5">
              <span className="font-mono text-3xl font-extrabold text-[#17251D] tabular-nums">
                {hasData ? moisture.toFixed(1) : "--"}
              </span>
              <span className="text-sm font-semibold text-[#77857B]">%</span>
            </div>
            {hasData && <TrendDelta current={moisture} previous={previous?.soil_moisture} unit="%" />}
          </div>
          <p className="mt-2 text-xs text-[#77857B]">
            Normal ({pumpControl.selected_crop}): {triggerPct.toFixed(0)}% – {targetPct.toFixed(0)}%
          </p>
        </article>

        {/* 4. Soil pH */}
        <article className="gg-card gg-card-interactive p-5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#77857B]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-[#EAF3EC] text-[#276B4E]">
                <FlaskConical className="h-4 w-4" />
              </span>
              Soil pH
            </span>
            <span
              className={`gg-badge ${
                !hasData
                  ? "bg-slate-100 text-slate-600"
                  : ph < 5.8 || ph > 7.5
                    ? "bg-amber-50 text-amber-800"
                    : "bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              {!hasData
                ? "No Sync"
                : ph < 5.8
                  ? "Acidic"
                  : ph > 7.5
                    ? "Alkaline"
                    : "Balanced"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-1.5">
              <span className="font-mono text-3xl font-extrabold text-[#17251D] tabular-nums">
                {hasData ? ph.toFixed(2) : "--"}
              </span>
              <span className="text-sm font-semibold text-[#77857B]">pH</span>
            </div>
            {hasData && <TrendDelta current={ph} previous={previous?.soil_ph} unit="" />}
          </div>
          <p className="mt-2 text-xs text-[#77857B]">Normal Range: 6.0 – 7.3 Neutral</p>
        </article>

        {/* 5. Water Availability */}
        <article className="gg-card gg-card-interactive p-5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#77857B]">
              <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-50 text-[#2563EB]">
                <Waves className="h-4 w-4" />
              </span>
              Water Availability
            </span>
            <span
              className={`gg-badge ${
                waterPct < 30 ? "bg-red-50 text-[#EF4444]" : "bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              {waterPct < 30 ? "Low Reserve" : "Sufficient"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-2">
              <span className="font-mono text-3xl font-extrabold text-[#17251D] tabular-nums">
                {hasData ? waterPct.toFixed(0) : "78"}
              </span>
              <span className="text-sm font-semibold text-[#77857B]">% Tank</span>
            </div>
            {hasData && (
              <TrendDelta current={waterPct} previous={previous?.water_availability_pct} unit="%" />
            )}
          </div>
          <p className="mt-2 text-xs text-[#77857B]">
            Reserve: {waterTankLiters.toLocaleString()} / {tankCapacityLiters.toLocaleString()} L
          </p>
        </article>

        {/* 6. Pump Status (and ESP32 Data Source Indicator) */}
        <article className="gg-card gg-card-interactive p-5">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-[#77857B]">
              <span
                className={`flex h-7 w-7 items-center justify-center rounded-lg ${
                  pumpControl.active_pump_on || pumpControl.manual_pump_on
                    ? "bg-blue-50 text-[#2563EB]"
                    : "bg-[#EAF3EC] text-[#276B4E]"
                }`}
              >
                <Power className="h-4 w-4" />
              </span>
              Pump Status
            </span>
            <span
              className={`gg-badge ${
                pumpControl.emergency_stop
                  ? "bg-red-50 text-[#EF4444]"
                  : pumpControl.active_pump_on || pumpControl.manual_pump_on
                    ? "bg-blue-50 text-[#2563EB]"
                    : "bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              {pumpControl.emergency_stop
                ? "E-STOP Latched"
                : pumpControl.active_pump_on || pumpControl.manual_pump_on
                  ? "Irrigating"
                  : "Standby"}
            </span>
          </div>
          <div className="mt-4 flex items-baseline justify-between gap-2">
            <div className="flex items-baseline gap-2">
              <span className="font-mono text-3xl font-extrabold text-[#17251D]">
                {pumpControl.active_pump_on || pumpControl.manual_pump_on ? "ON" : "OFF"}
              </span>
              <span className="text-sm font-semibold text-[#77857B]">
                {pumpControl.active_pump_on || pumpControl.manual_pump_on
                  ? `${pumpControl.remaining_sec}s left`
                  : `${pumpControl.flow_rate_lps.toFixed(1)} L/s cap`}
              </span>
            </div>
            <span className="text-[11px] font-semibold text-[#77857B]">
              {pumpControl.control_mode.toUpperCase()}
            </span>
          </div>
          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span
              className={`gg-badge ${
                latest?.is_simulated === false
                  ? "bg-[#276B4E] text-white"
                  : "bg-blue-50 text-[#2563EB]"
              }`}
            >
              {latest?.is_simulated === false
                ? "ESP32 Hardware"
                : latest
                  ? "Simulated Mode"
                  : connectivity.label}
            </span>
            <span className="text-[#77857B]">
              Dispensed: {pumpControl.water_dispensed_liters.toFixed(1)} L
            </span>
          </div>
        </article>
      </section>

      {/* Historical Sensor Charts */}
      <section className="gg-card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-[#17251D]">
              {detailed ? "Farm Environment Analytics (4 Sensors)" : "Sensor Telemetry History"}
            </h2>
            <p className="text-xs text-[#77857B]">
              Continuous chronological readings (Temperature, Humidity, Soil Moisture &amp; Soil pH)
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {onChangeRangeWindow && (
              <div className="flex rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-0.5 text-xs">
                {[
                  { id: "24h" as const, label: "Last 24 hours" },
                  { id: "7d" as const, label: "Last 7 days" },
                  { id: "30d" as const, label: "Last 30 days" },
                ].map((opt) => (
                  <button
                    key={opt.id}
                    type="button"
                    onClick={() => onChangeRangeWindow(opt.id)}
                    className={`rounded-lg px-2.5 py-1 font-semibold transition-colors ${
                      rangeWindow === opt.id
                        ? "bg-[#0B3022] text-white"
                        : "text-[#77857B] hover:text-[#17251D]"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>
            )}
            <span className="gg-badge border border-[#E9E8DC] bg-[#F7F8F5] text-[#77857B]">
              <Activity className="h-3.5 w-3.5 text-[#276B4E]" />
              {history.length} Points
            </span>
          </div>
        </div>

        {chartData.length === 0 ? (
          <div className="flex h-56 items-center justify-center rounded-xl border border-dashed border-[#E9E8DC] bg-[#F7F8F5] text-sm text-[#77857B]">
            No ESP32 or simulated sensor readings ingested yet. Dispatch a simulated reading below to populate live charts.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="h-60 w-full">
              <p className="mb-1 text-xs font-semibold text-[#77857B]">Soil Moisture Trend (%)</p>
              <ResponsiveContainer width="100%" height="90%">
                <AreaChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <defs>
                    <linearGradient id="ggMoist" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#276B4E" stopOpacity={0.28} />
                      <stop offset="95%" stopColor="#276B4E" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                  <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "12px",
                      borderColor: "#E9E8DC",
                      fontSize: "12px",
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="moisture"
                    name="Soil Moisture (%)"
                    stroke="#276B4E"
                    strokeWidth={2.3}
                    fill="url(#ggMoist)"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            <div className="h-60 w-full">
              <p className="mb-1 text-xs font-semibold text-[#77857B]">Temperature (°C) &amp; Humidity (% RH)</p>
              <ResponsiveContainer width="100%" height="90%">
                <AreaChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                  <defs>
                    <linearGradient id="ggTemp" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#F59E0B" stopOpacity={0.2} />
                      <stop offset="95%" stopColor="#F59E0B" stopOpacity={0.02} />
                    </linearGradient>
                    <linearGradient id="ggHum" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#2563EB" stopOpacity={0.18} />
                      <stop offset="95%" stopColor="#2563EB" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                  <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                  <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "12px",
                      borderColor: "#E9E8DC",
                      fontSize: "12px",
                    }}
                  />
                  <Area type="monotone" dataKey="temp" name="Temperature (°C)" stroke="#F59E0B" strokeWidth={2} fill="url(#ggTemp)" />
                  <Area type="monotone" dataKey="humidity" name="Humidity (% RH)" stroke="#2563EB" strokeWidth={2} fill="url(#ggHum)" />
                </AreaChart>
              </ResponsiveContainer>
            </div>

            {detailed && (
              <div className="h-56 w-full lg:col-span-2">
                <p className="mb-1 text-xs font-semibold text-[#77857B]">Soil pH Stability Graph (pH 4.0 – 9.0)</p>
                <ResponsiveContainer width="100%" height="88%">
                  <AreaChart data={chartData} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
                    <defs>
                      <linearGradient id="ggPh" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#A6D65A" stopOpacity={0.38} />
                        <stop offset="95%" stopColor="#A6D65A" stopOpacity={0.04} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                    <XAxis dataKey="time" tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <YAxis domain={[4, 9]} tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <Tooltip
                      contentStyle={{
                        borderRadius: "12px",
                        borderColor: "#E9E8DC",
                        fontSize: "12px",
                      }}
                    />
                    <Area
                      type="monotone"
                      dataKey="ph"
                      name="Soil pH"
                      stroke="#0B3022"
                      strokeWidth={2.2}
                      fill="url(#ggPh)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        )}
      </section>

      {/* Simulated Field Data Dispatcher (explicitly separated from actual ESP32 hardware) */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-bold text-[#17251D]">
              Field Telemetry Simulator (Development &amp; Demo Mode)
            </h3>
            <p className="text-xs text-[#77857B]">
              Pings injected here are marked as <strong>Simulated Telemetry</strong> and stored alongside real ESP32 packets.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            {[
              { id: "normal_optimal" as const, label: "Normal Field" },
              { id: "dry_drought" as const, label: "Dry Drought (28%)" },
              { id: "rain_incoming" as const, label: "Rain Incoming" },
              { id: "heatwave_stress" as const, label: "Heatwave (41°C)" },
            ].map((preset) => (
              <button
                key={preset.id}
                type="button"
                onClick={() => onSimulateScenario(preset.id)}
                className="gg-btn-secondary px-3 py-1.5 text-xs"
              >
                {preset.label}
              </button>
            ))}
          </div>
        </div>

        {detailed && (
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[#E9E8DC] pt-4 sm:grid-cols-6">
            <label className="text-xs font-medium text-[#77857B]">
              Moisture (%)
              <input
                type="number"
                value={simMoisture}
                min={0}
                max={100}
                step={0.5}
                onChange={(e) => setSimMoisture(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Temp (°C)
              <input
                type="number"
                value={simTemp}
                min={0}
                max={60}
                step={0.5}
                onChange={(e) => setSimTemp(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Humidity (%)
              <input
                type="number"
                value={simHumidity}
                min={0}
                max={100}
                step={1}
                onChange={(e) => setSimHumidity(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Soil pH
              <input
                type="number"
                value={simPh}
                min={3.5}
                max={9.5}
                step={0.1}
                onChange={(e) => setSimPh(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Tank Water (%)
              <input
                type="number"
                value={simWater}
                min={0}
                max={100}
                step={1}
                onChange={(e) => setSimWater(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <div className="flex items-end">
              <button
                type="button"
                onClick={() =>
                  onDispatchSimulatedReading({
                    soil_moisture: simMoisture,
                    temperature: simTemp,
                    humidity: simHumidity,
                    soil_ph: simPh,
                    water_availability_pct: simWater,
                    is_simulated: true,
                  })
                }
                className="gg-btn-primary inline-flex w-full items-center justify-center gap-1.5 px-3 py-2 text-xs"
              >
                <Send className="h-3.5 w-3.5" />
                Send Simulated Ping
              </button>
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
