import { useEffect, useState } from "react";
import { Activity, Cpu, Play, Power, RefreshCw } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../lib/api";
import type { Farm, SensorReading } from "../types/agri";

interface SensorMonitoringPageProps {
  farm: Farm;
  onFarmUpdated: () => void;
}

export function SensorMonitoringPage({ farm, onFarmUpdated }: SensorMonitoringPageProps) {
  const [readings, setReadings] = useState<SensorReading[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchHistory = async () => {
    try {
      setError(null);
      const data = await api.getSensorHistory(farm.id, 40);
      setReadings(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch sensor telemetry.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
    const timer = setInterval(fetchHistory, 10000);
    return () => clearInterval(timer);
  }, [farm.id]);

  const handleToggleSim = async () => {
    setBusy(true);
    try {
      await api.toggleSimulator(farm.id, !farm.simulation_enabled);
      onFarmUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle simulator.");
    } finally {
      setBusy(false);
    }
  };

  const handleTick = async () => {
    setBusy(true);
    try {
      await api.simulateTick(farm.id);
      await fetchHistory();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to simulate reading.");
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
            Streaming telemetry from ESP32 hardware (`POST /api/sensors/ingest`) or built-in simulation mode.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={handleToggleSim}
            disabled={busy}
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-semibold border cursor-pointer ${
              farm.simulation_enabled
                ? "bg-teal-50 text-teal-800 border-teal-200"
                : "bg-slate-100 text-slate-700 border-slate-200"
            }`}
          >
            <Power className="h-3.5 w-3.5" />
            {farm.simulation_enabled ? "Simulation Mode: ON" : "Simulation Mode: OFF"}
          </button>

          {farm.simulation_enabled && (
            <button
              type="button"
              onClick={handleTick}
              disabled={busy}
              className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
            >
              <Play className="h-3.5 w-3.5" /> Generate Reading Now
            </button>
          )}

          <button
            type="button"
            onClick={fetchHistory}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-200 bg-white text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {latest && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <div className="agri-card p-3.5">
            <p className="text-[11px] text-slate-500 font-semibold">MOISTURE ({latest.data_type})</p>
            <p className="text-xl font-bold text-emerald-900 mt-1">{latest.soil_moisture}%</p>
          </div>
          <div className="agri-card p-3.5">
            <p className="text-[11px] text-slate-500 font-semibold">TEMPERATURE</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{latest.temperature}°C</p>
          </div>
          <div className="agri-card p-3.5">
            <p className="text-[11px] text-slate-500 font-semibold">HUMIDITY</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{latest.humidity}%</p>
          </div>
          <div className="agri-card p-3.5">
            <p className="text-[11px] text-slate-500 font-semibold">SOIL PH</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{latest.soil_ph}</p>
          </div>
          <div className="agri-card p-3.5">
            <p className="text-[11px] text-slate-500 font-semibold">LIGHT</p>
            <p className="text-xl font-bold text-slate-900 mt-1">{Math.round(latest.light_intensity)} lx</p>
          </div>
          <div className="agri-card p-3.5">
            <p className="text-[11px] text-slate-500 font-semibold">SOURCE NODE</p>
            <p className="text-xs font-bold text-emerald-800 mt-2 truncate">{latest.device_id}</p>
          </div>
        </div>
      )}

      <div className="agri-card p-5">
        <h2 className="font-semibold text-slate-900 mb-3">Multi-Sensor Telemetry Timeline</h2>
        {loading && readings.length === 0 ? (
          <p className="text-sm text-slate-500">Loading chart...</p>
        ) : (
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="time" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="moisture" name="Moisture (%)" stroke="#15803d" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="temperature" name="Temp (°C)" stroke="#d97706" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="humidity" name="Humidity (%)" stroke="#0284c7" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>

      {/* ESP32 Integration Endpoint Reference */}
      <div className="agri-card p-5 space-y-2 bg-emerald-50/40">
        <div className="flex items-center gap-2 font-semibold text-sm text-emerald-950">
          <Cpu className="h-4 w-4 text-emerald-700" /> ESP32 Hardware Ingestion Details
        </div>
        <p className="text-xs text-slate-600">
          Target Farm ID: <strong>{farm.id}</strong> · Device ID: <strong>{farm.esp32_device_id}</strong> · Endpoint:{" "}
          <code className="bg-white px-1.5 py-0.5 rounded border border-emerald-200">POST /api/sensors/ingest</code>{" "}
          with header <code className="bg-white px-1.5 py-0.5 rounded border border-emerald-200">X-Device-Token</code>.
        </p>
      </div>

      {/* Recent Table */}
      <div className="agri-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-emerald-50 text-emerald-900 border-b border-emerald-100">
            <tr>
              <th className="p-3">Time</th>
              <th className="p-3">Type</th>
              <th className="p-3">Moisture</th>
              <th className="p-3">Temp</th>
              <th className="p-3">Humidity</th>
              <th className="p-3">pH</th>
              <th className="p-3">Light (lux)</th>
              <th className="p-3">NPK</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {[...readings].reverse().slice(0, 12).map((r) => (
              <tr key={r.id} className="hover:bg-emerald-50/30">
                <td className="p-3 font-medium">{new Date(r.recorded_at).toLocaleString()}</td>
                <td className="p-3">
                  <span className="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 text-emerald-800">
                    {r.data_type}
                  </span>
                </td>
                <td className="p-3">{r.soil_moisture}%</td>
                <td className="p-3">{r.temperature}°C</td>
                <td className="p-3">{r.humidity}%</td>
                <td className="p-3">{r.soil_ph}</td>
                <td className="p-3">{Math.round(r.light_intensity)}</td>
                <td className="p-3">
                  {r.nitrogen}/{r.phosphorus}/{r.potassium}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
