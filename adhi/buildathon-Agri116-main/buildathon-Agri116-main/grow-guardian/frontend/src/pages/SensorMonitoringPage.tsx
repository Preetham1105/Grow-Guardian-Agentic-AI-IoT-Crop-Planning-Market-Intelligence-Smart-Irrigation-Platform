import { useEffect, useState } from "react";
import { Activity, Cpu, Play, Power, RefreshCw } from "lucide-react";
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import type { ConnectionStatus, SensorReading } from "../types/growGuardian";

interface SensorMonitoringPageProps {
  onFarmChanged: () => void;
}

export function SensorMonitoringPage({ onFarmChanged }: SensorMonitoringPageProps) {
  const [readings, setReadings] = useState<SensorReading[]>([]);
  const [conn, setConn] = useState<ConnectionStatus | null>(null);
  const [simEnabled, setSimEnabled] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const [latestRes, histRes, settingsRes] = await Promise.all([
        api.getLatestSensor(),
        api.getSensorHistory("farm-mandya-01", 48),
        api.getSettings(),
      ]);
      setConn(latestRes.connection_status);
      setReadings(histRes.readings);
      setSimEnabled(settingsRes.farm.simulation_enabled);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sensor data.");
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, []);

  const toggleSim = async () => {
    setBusy(true);
    try {
      await api.setSimulationMode(!simEnabled);
      setSimEnabled(!simEnabled);
      onFarmChanged();
      await load();
    } finally {
      setBusy(false);
    }
  };

  const triggerTick = async () => {
    setBusy(true);
    try {
      await api.simulateTick();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed.");
    } finally {
      setBusy(false);
    }
  };

  const latest = readings[readings.length - 1];
  const chartData = readings.map((r) => ({
    time: new Date(r.recorded_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }),
    moisture: r.soil_moisture,
    temperature: r.temperature,
    humidity: r.humidity,
    ph: r.soil_ph,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Activity className="h-5 w-5 text-emerald-700" /> Live IoT Sensor Monitoring
          </h1>
          <p className="text-xs text-slate-600">
            ESP32 Soil Moisture, DHT22 Temp/Humidity, Soil pH & Light monitoring synced with Firebase RTDB.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={toggleSim}
            disabled={busy}
            className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-semibold border cursor-pointer ${
              simEnabled ? "bg-teal-50 text-teal-900 border-teal-200" : "bg-slate-100 text-slate-700 border-slate-200"
            }`}
          >
            <Power className="h-3.5 w-3.5" /> {simEnabled ? "Simulation: ON" : "Simulation: OFF"}
          </button>

          {simEnabled && (
            <button
              type="button"
              onClick={triggerTick}
              disabled={busy}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
            >
              <Play className="h-3.5 w-3.5" /> Generate Sensor Reading
            </button>
          )}

          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </div>

      {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>}

      {conn && (
        <div className="gg-card p-4 flex flex-wrap items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2">
            <span className={`h-2.5 w-2.5 rounded-full ${conn.connected ? "bg-emerald-500" : "bg-red-500"}`} />
            <strong>Connection Status:</strong> {conn.status_label}
            {conn.device_id && <span className="text-slate-500">({conn.device_id})</span>}
          </div>
          <span className="text-slate-500">
            Last packet: {conn.seconds_since_last_reading !== null ? `${conn.seconds_since_last_reading}s ago` : "N/A"}
          </span>
        </div>
      )}

      {latest && (
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
          <div className="gg-card p-4">
            <p className="text-[11px] font-semibold text-slate-500">SOIL MOISTURE ({latest.data_type})</p>
            <p className="text-2xl font-bold text-emerald-900 mt-1">{latest.soil_moisture}%</p>
          </div>
          <div className="gg-card p-4">
            <p className="text-[11px] font-semibold text-slate-500">TEMPERATURE (DHT22)</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{latest.temperature}°C</p>
          </div>
          <div className="gg-card p-4">
            <p className="text-[11px] font-semibold text-slate-500">HUMIDITY (DHT22)</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{latest.humidity}%</p>
          </div>
          <div className="gg-card p-4">
            <p className="text-[11px] font-semibold text-slate-500">SOIL PH</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{latest.soil_ph}</p>
          </div>
          <div className="gg-card p-4">
            <p className="text-[11px] font-semibold text-slate-500">LIGHT (OPTIONAL)</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">
              {latest.light_intensity ? `${Math.round(latest.light_intensity)} lx` : "--"}
            </p>
          </div>
        </div>
      )}

      <div className="gg-card p-5">
        <h2 className="font-semibold text-sm text-slate-900 mb-3">Historical Sensor Telemetry</h2>
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={chartData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="time" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip />
              <Legend />
              <Line type="monotone" dataKey="moisture" name="Moisture %" stroke="#15803d" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="temperature" name="Temp °C" stroke="#d97706" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="humidity" name="Humidity %" stroke="#0284c7" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </div>

      <div className="gg-card p-4 text-xs text-slate-700 flex items-center gap-2">
        <Cpu className="h-4 w-4 text-emerald-700 shrink-0" />
        <span>
          ESP32 Ingestion Endpoint: <code className="bg-emerald-50 px-1.5 py-0.5 rounded">POST /api/sensors/ingest</code>{" "}
          with <code className="bg-emerald-50 px-1.5 py-0.5 rounded">X-Device-Token</code> header. Invalid/zero frames are rejected.
        </span>
      </div>
    </div>
  );
}
