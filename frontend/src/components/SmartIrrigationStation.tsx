import React, { useState } from "react";
import {
  AlertOctagon,
  CheckCircle2,
  CloudRain,
  Droplets,
  Lock,
  Power,
  ShieldAlert,
  ShieldCheck,
  Sliders,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type {
  IrrigationCycleItem,
  PumpControlState,
  SensorReading,
  WeatherForecast,
} from "../types/growGuardian";
import { formatClock } from "../services/api";

interface SmartIrrigationStationProps {
  pumpControl: PumpControlState;
  remainingSec: number;
  dispensedLiters: number;
  todayWaterLiters: number;
  lastIrrigationTime?: string | null;
  cycles: IrrigationCycleItem[];
  dailySeries?: Array<{ date: string; liters: number; cycles: number }>;
  weather?: WeatherForecast | null;
  latestSensor?: SensorReading | null;
  onManualCommand: (
    action: "pump_on" | "pump_off" | "emergency_stop" | "clear_emergency_stop",
    durationSec?: number
  ) => void;
  onModeChange: (payload: {
    mode: "auto" | "manual" | "human_approval";
    moisture_trigger_pct?: number;
    moisture_target_pct?: number;
    max_runtime_safety_sec?: number;
    hardware_authorized?: boolean;
  }) => void;
  onApprovePending: () => void;
  detailed?: boolean;
}

function formatTimer(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

export default function SmartIrrigationStation({
  pumpControl,
  remainingSec,
  dispensedLiters,
  todayWaterLiters,
  lastIrrigationTime,
  cycles,
  dailySeries = [],
  weather,
  latestSensor,
  onManualCommand,
  onModeChange,
  onApprovePending,
  detailed = false,
}: SmartIrrigationStationProps) {
  const [durationInput, setDurationInput] = useState(
    Math.min(pumpControl.max_runtime_safety_sec || 900, pumpControl.manual_duration_sec || 300)
  );
  const [triggerInput, setTriggerInput] = useState(pumpControl.moisture_trigger_pct || 42);
  const [targetInput, setTargetInput] = useState(pumpControl.moisture_target_pct || 62);
  const [safetyLimitInput, setSafetyLimitInput] = useState(pumpControl.max_runtime_safety_sec || 900);

  const isManual = pumpControl.control_mode === "manual";
  const isEmergency = Boolean(pumpControl.emergency_stop);
  const isPumpOn = !isEmergency && (isManual ? pumpControl.manual_pump_on : pumpControl.active_pump_on);

  return (
    <div className="space-y-5">
      <section className="gg-card p-6">
        {/* Title & Operating Mode Row */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#E9E8DC] pb-4">
          <div>
            <div className="flex items-center gap-2.5">
              <h2 className="text-lg font-extrabold text-[#17251D]">
                Smart Irrigation Control Station
              </h2>
              <span
                className={`gg-badge ${
                  isEmergency
                    ? "bg-red-100 text-[#EF4444]"
                    : isPumpOn
                      ? "bg-[#276B4E] text-white"
                      : "bg-[#EAF3EC] text-[#0B3022]"
                }`}
              >
                {isEmergency ? "EMERGENCY STOP" : isPumpOn ? "PUMP RUNNING (ON)" : "STANDBY (OFF)"}
              </span>
            </div>
            <p className="mt-1 text-xs text-[#77857B]">
              Target Crop: <strong>{pumpControl.selected_crop}</strong> &bull; Threshold{" "}
              {pumpControl.moisture_trigger_pct}% &rarr; Target {pumpControl.moisture_target_pct}% &bull; Max Safety Cap{" "}
              {pumpControl.max_runtime_safety_sec}s
            </p>
          </div>

          {/* Automatic / Manual / Human Approval Switch */}
          <div className="inline-flex rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-1">
            {[
              { id: "auto" as const, label: "Automatic Mode" },
              { id: "manual" as const, label: "Manual Mode" },
              { id: "human_approval" as const, label: "Approval Gate" },
            ].map((m) => (
              <button
                key={m.id}
                type="button"
                onClick={() => onModeChange({ mode: m.id })}
                className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-all ${
                  pumpControl.control_mode === m.id
                    ? "bg-[#276B4E] text-white shadow-2xs"
                    : "text-[#77857B] hover:text-[#17251D]"
                }`}
              >
                {m.label}
              </button>
            ))}
          </div>
        </div>

        {/* Pending Approval Banner */}
        {pumpControl.pending_approval && !isEmergency && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 p-4">
            <div className="flex items-start gap-2.5 text-xs text-amber-900">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-[#F59E0B]" />
              <div>
                <p className="font-bold">Farmer Authorization Required Before Pump Activation</p>
                <p className="mt-0.5">{pumpControl.pending_reason || "Soil moisture fell below threshold."}</p>
              </div>
            </div>
            <button type="button" onClick={onApprovePending} className="gg-btn-primary px-4 py-2 text-xs">
              Authorize &amp; Start Pump ({pumpControl.pending_duration_sec || 300}s)
            </button>
          </div>
        )}

        {/* Emergency Stop Alert Lock Banner */}
        {isEmergency && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4">
            <div className="flex items-center gap-2.5 text-xs text-red-900">
              <AlertOctagon className="h-5 w-5 shrink-0 text-[#EF4444]" />
              <div>
                <p className="font-bold">Emergency STOP Latched — Relay Locked OFF</p>
                <p>No automatic or manual pump command can start until safety lock is cleared.</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => onManualCommand("clear_emergency_stop")}
              className="rounded-lg border border-red-300 bg-white px-3.5 py-2 text-xs font-bold text-red-700 hover:bg-red-100"
            >
              Reset Emergency Lock
            </button>
          </div>
        )}

        {/* Live Telemetry & Large Tactile Pump Controls Grid */}
        <div className="mt-5 grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Status & Water Metrics */}
          <div className="grid grid-cols-2 gap-3 lg:col-span-6">
            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Pump Timer</span>
              <p className="mt-1 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {isPumpOn ? formatTimer(remainingSec) : "00:00"}
              </p>
              <span className="text-[11px] text-[#77857B]">Remaining cycle</span>
            </div>

            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Cycle Flow</span>
              <p className="mt-1 font-mono text-2xl font-extrabold text-[#276B4E] tabular-nums">
                {dispensedLiters.toFixed(1)} L
              </p>
              <span className="text-[11px] text-[#77857B]">@ {pumpControl.flow_rate_lps} L/s</span>
            </div>

            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Today Used</span>
              <p className="mt-1 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {todayWaterLiters.toFixed(0)} L
              </p>
              <span className="text-[11px] text-[#77857B]">Logged consumption</span>
            </div>

            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Last Irrigation</span>
              <p className="mt-1 font-mono text-xl font-extrabold text-[#17251D] tabular-nums">
                {lastIrrigationTime ? formatClock(lastIrrigationTime) : "None yet"}
              </p>
              <span className="text-[11px] text-[#77857B]">
                {cycles[0] ? `${cycles[0].water_dispensed_liters.toFixed(1)} L (${cycles[0].status})` : "No prior cycle"}
              </span>
            </div>
          </div>

          {/* Large Easy-to-Operate Action Buttons */}
          <div className="flex flex-col justify-between gap-3 lg:col-span-6">
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]">
                <Sliders className="h-3.5 w-3.5 text-[#276B4E]" />
                Duration (s):
                <input
                  type="number"
                  min={30}
                  max={pumpControl.max_runtime_safety_sec || 900}
                  step={30}
                  value={durationInput}
                  onChange={(e) =>
                    setDurationInput(
                      Math.min(pumpControl.max_runtime_safety_sec || 900, Math.max(30, Number(e.target.value) || 300))
                    )
                  }
                  className="w-20 rounded-md border border-[#E9E8DC] bg-white px-2 py-1 font-mono text-xs"
                />
              </label>

              <button
                type="button"
                disabled={isEmergency}
                onClick={() => onManualCommand("pump_on", durationInput)}
                className="gg-btn-primary inline-flex flex-1 items-center justify-center gap-2 px-4 py-3 text-sm disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Power className="h-4 w-4" />
                WATER PUMP ON
              </button>

              <button
                type="button"
                onClick={() => onManualCommand("pump_off", 0)}
                className="gg-btn-secondary inline-flex flex-1 items-center justify-center gap-2 px-4 py-3 text-sm"
              >
                <Droplets className="h-4 w-4" />
                WATER PUMP OFF
              </button>

              <button
                type="button"
                onClick={() => onManualCommand("emergency_stop", 0)}
                className="gg-btn-danger inline-flex flex-1 items-center justify-center gap-2 px-4 py-3 text-sm"
              >
                <AlertOctagon className="h-4 w-4" />
                EMERGENCY STOP
              </button>
            </div>

            {/* Hardware Authorization Interlock & Open-Meteo Weather Safety Gate */}
            {weather && weather.available && weather.forecast_24h && (
              <div className="flex items-start gap-2.5 rounded-xl border border-blue-200 bg-blue-50/75 px-3.5 py-2.5 text-xs text-[#17251D]">
                <CloudRain className="mt-0.5 h-4 w-4 shrink-0 text-[#2563EB]" />
                <div>
                  <p className="font-bold text-[#0B3022]">
                    Open-Meteo Weather Check ({weather.location}):{" "}
                    {weather.forecast_24h.rain_probability_percent}% Rain Prob /{" "}
                    {weather.forecast_24h.expected_rain_mm} mm (24h)
                  </p>
                  <p className="mt-0.5 text-[11px] text-[#77857B]">
                    {(weather.forecast_24h.rain_probability_percent >= 60 ||
                      weather.forecast_24h.expected_rain_mm >= 5) &&
                    (latestSensor?.soil_moisture ?? 45) < (pumpControl.moisture_trigger_pct || 42)
                      ? "Soil is dry, but rainfall is expected soon — configured rules delay pump unless moisture drops below 20%. Manual buttons always stay under farmer control."
                      : (latestSensor?.soil_moisture ?? 45) < (pumpControl.moisture_trigger_pct || 42)
                        ? "Dry soil & low rain chance — scheduled irrigation advisory active; pump obeys mode & hardware safety interlocks."
                        : "Soil moisture and weather outlook are stable. Farmer manual control and Emergency STOP remain authoritative."}
                  </p>
                </div>
              </div>
            )}

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E9E8DC] bg-[#EAF3EC]/60 px-3.5 py-2 text-xs">
              <span className="flex items-center gap-1.5 font-medium text-[#0B3022]">
                {pumpControl.hardware_authorized ? (
                  <ShieldCheck className="h-4 w-4 text-[#276B4E]" />
                ) : (
                  <Lock className="h-4 w-4 text-[#F59E0B]" />
                )}
                {pumpControl.hardware_authorized
                  ? "Physical Relay Hardware Armed (User Authorized)"
                  : "Physical Hardware Safe Lock (Requires Authorization for Live Relays)"}
              </span>
              <button
                type="button"
                onClick={() =>
                  onModeChange({
                    mode: pumpControl.control_mode,
                    hardware_authorized: !pumpControl.hardware_authorized,
                  })
                }
                className="font-semibold text-[#276B4E] underline hover:text-[#0B3022]"
              >
                {pumpControl.hardware_authorized ? "Disarm Hardware" : "Authorize Hardware"}
              </button>
            </div>
          </div>
        </div>

        {/* Threshold & Safety Limit Configuration */}
        {detailed && (
          <div className="mt-5 grid grid-cols-1 gap-3 border-t border-[#E9E8DC] pt-4 sm:grid-cols-4">
            <label className="text-xs font-medium text-[#77857B]">
              Moisture Trigger Threshold (%)
              <input
                type="number"
                value={triggerInput}
                min={15}
                max={80}
                onChange={(e) => setTriggerInput(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Target Stop Moisture (%)
              <input
                type="number"
                value={targetInput}
                min={30}
                max={90}
                onChange={(e) => setTargetInput(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <label className="text-xs font-medium text-[#77857B]">
              Max Safety Runtime Limit (sec)
              <input
                type="number"
                value={safetyLimitInput}
                min={60}
                max={1800}
                step={60}
                onChange={(e) => setSafetyLimitInput(Number(e.target.value))}
                className="mt-1 w-full rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-1.5 font-mono text-sm font-semibold text-[#17251D]"
              />
            </label>
            <div className="flex items-end">
              <button
                type="button"
                onClick={() =>
                  onModeChange({
                    mode: pumpControl.control_mode,
                    moisture_trigger_pct: triggerInput,
                    moisture_target_pct: targetInput,
                    max_runtime_safety_sec: safetyLimitInput,
                  })
                }
                className="gg-btn-primary w-full px-4 py-2 text-xs"
              >
                Save Thresholds &amp; Safety Cap
              </button>
            </div>
          </div>
        )}
      </section>

      {/* Irrigation History Chart + Cycle History Table */}
      {detailed && (
        <div className="space-y-5">
          <section className="gg-card p-5">
            <h3 className="text-base font-bold text-[#17251D]">Irrigation Volume History Graph</h3>
            <p className="mb-3 text-xs text-[#77857B]">
              Daily irrigation water dispensed (liters) calculated directly from logged pump cycles
            </p>
            {dailySeries.length === 0 ? (
              <p className="rounded-xl border border-dashed border-[#E9E8DC] bg-[#F7F8F5] p-6 text-center text-xs text-[#77857B]">
                Run or complete at least one irrigation cycle to populate the daily irrigation graph.
              </p>
            ) : (
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dailySeries} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                    <Bar dataKey="liters" name="Dispensed (L)" fill="#276B4E" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </section>

          <section className="gg-card p-5">
            <h3 className="text-base font-bold text-[#17251D]">Irrigation Cycle History</h3>
          <p className="mb-3 text-xs text-[#77857B]">
            Audit log of completed automatic, farmer-approved, manual, and emergency-halted cycles
          </p>
          {cycles.length === 0 ? (
            <p className="rounded-xl border border-dashed border-[#E9E8DC] bg-[#F7F8F5] p-6 text-center text-xs text-[#77857B]">
              No completed irrigation cycles recorded yet.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-[#E9E8DC] text-[11px] font-semibold uppercase text-[#77857B]">
                    <th className="py-2.5 pr-4">Ended</th>
                    <th className="py-2.5 pr-4">Device</th>
                    <th className="py-2.5 pr-4">Trigger</th>
                    <th className="py-2.5 pr-4">Runtime</th>
                    <th className="py-2.5 pr-4">Water Dispensed</th>
                    <th className="py-2.5">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#E9E8DC]/60">
                  {cycles.map((c) => (
                    <tr key={c.id}>
                      <td className="py-2.5 pr-4 font-mono text-[#77857B]">{formatClock(c.ended_at)}</td>
                      <td className="py-2.5 pr-4 font-mono font-semibold">{c.device_id}</td>
                      <td className="py-2.5 pr-4">{c.trigger_source}</td>
                      <td className="py-2.5 pr-4 font-mono tabular-nums">{c.actual_duration_sec}s</td>
                      <td className="py-2.5 pr-4 font-mono font-semibold text-[#276B4E] tabular-nums">
                        {c.water_dispensed_liters.toFixed(1)} L
                      </td>
                      <td className="py-2.5">
                        <span className="inline-flex items-center gap-1 font-semibold capitalize">
                          <CheckCircle2 className="h-3.5 w-3.5 text-[#276B4E]" />
                          {c.status.replace("_", " ")}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        </div>
      )}
    </div>
  );
}
