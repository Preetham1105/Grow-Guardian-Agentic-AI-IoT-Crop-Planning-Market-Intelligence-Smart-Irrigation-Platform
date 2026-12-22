import { useEffect, useState } from "react";
import { Download, FileSpreadsheet } from "lucide-react";
import { api } from "../lib/api";
import type { IrrigationEvent, ResourceOptimizationReport, SensorReading } from "../types/growGuardian";

export function ReportsPage() {
  const [data, setData] = useState<{
    optimization: ResourceOptimizationReport;
    recent_sensors: SensorReading[];
    irrigation_logs: IrrigationEvent[];
    ai_decisions: Array<Record<string, unknown>>;
  } | null>(null);

  useEffect(() => {
    api.getFullReports().then(setData);
  }, []);

  if (!data) {
    return <div className="gg-card p-6 text-sm">Loading Grow Guardian farm reports...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <FileSpreadsheet className="h-5 w-5 text-emerald-700" /> Farm Reports & Exports
          </h1>
          <p className="text-xs text-slate-600">
            Audit telemetry snapshots, water pump runs, and AI crop selection decisions.
          </p>
        </div>

        <button
          type="button"
          onClick={() => api.exportCsv()}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
        >
          <Download className="h-4 w-4" /> Download Sensor CSV
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="gg-card p-5 space-y-3">
          <h2 className="font-semibold text-sm text-slate-900">AI Crop & Resource Decisions Log</h2>
          {data.ai_decisions.length === 0 ? (
            <p className="text-xs text-slate-500">No AI decisions recorded yet.</p>
          ) : (
            <div className="space-y-2 text-xs">
              {data.ai_decisions.map((d, idx) => (
                <div key={idx} className="rounded-xl border border-emerald-100 p-3 space-y-1">
                  <p className="font-bold text-emerald-950">
                    Recommended: {String(d.recommended_vegetable || "N/A")} (Suitability:{" "}
                    {String(d.suitability_score || "--")}%)
                  </p>
                  <p className="text-slate-600">{String(d.summary || "")}</p>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="gg-card p-5 space-y-3">
          <h2 className="font-semibold text-sm text-slate-900">Recent Telemetry Snapshot</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-emerald-50">
                <tr>
                  <th className="p-2">Time</th>
                  <th className="p-2">Type</th>
                  <th className="p-2">Moist</th>
                  <th className="p-2">Temp</th>
                  <th className="p-2">pH</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {[...data.recent_sensors].reverse().slice(0, 8).map((s) => (
                  <tr key={s.id}>
                    <td className="p-2">{new Date(s.recorded_at).toLocaleTimeString()}</td>
                    <td className="p-2">{s.data_type}</td>
                    <td className="p-2">{s.soil_moisture}%</td>
                    <td className="p-2">{s.temperature}°C</td>
                    <td className="p-2">{s.soil_ph}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
