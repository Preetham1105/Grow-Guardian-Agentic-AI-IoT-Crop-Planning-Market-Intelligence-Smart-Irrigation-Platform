import { useEffect, useState } from "react";
import { BarChart3, Download } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import type { Farm, ReportsSummary } from "../types/agri";

interface ReportsAnalyticsPageProps {
  farm: Farm;
}

export function ReportsAnalyticsPage({ farm }: ReportsAnalyticsPageProps) {
  const [summary, setSummary] = useState<ReportsSummary | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getReportsSummary(farm.id)
      .then(setSummary)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load report."));
  }, [farm.id]);

  const handleExport = async () => {
    try {
      await api.downloadCsvReport(farm.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "CSV export failed.");
    }
  };

  if (!summary) {
    return (
      <div className="agri-card p-6 text-sm text-slate-600">
        {error || "Loading sustainability analytics..."}
      </div>
    );
  }

  const r = summary.resource_report;
  const waterComparison = [
    { name: "Precision Drip (Est.)", Liters: r.total_estimated_water_liters },
    { name: "Flood Baseline (Est.)", Liters: r.baseline_flood_irrigation_liters },
    { name: "Water Saved (Est.)", Liters: r.estimated_water_saved_liters },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <BarChart3 className="h-5 w-5 text-emerald-700" /> Sustainability Reports & Resource Analytics
          </h1>
          <p className="text-xs text-slate-600">
            Water consumption efficiency, sensor averages, and historical AI/irrigation audits.
          </p>
        </div>

        <button
          type="button"
          onClick={handleExport}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
        >
          <Download className="h-4 w-4" /> Export Sensor CSV
        </button>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="agri-card p-4">
          <p className="text-xs text-slate-500">Est. Water Saved</p>
          <p className="text-2xl font-bold text-emerald-800 mt-1">
            {r.estimated_water_saved_liters.toLocaleString()} L
          </p>
          <p className="text-[11px] text-slate-500">Efficiency gain: {r.water_efficiency_pct}%</p>
        </div>
        <div className="agri-card p-4">
          <p className="text-xs text-slate-500">Avg Wastage Reduction</p>
          <p className="text-2xl font-bold text-emerald-800 mt-1">{r.avg_wastage_reduction_pct}%</p>
          <p className="text-[11px] text-slate-500">Targeted NPK planning</p>
        </div>
        <div className="agri-card p-4">
          <p className="text-xs text-slate-500">Avg Soil Moisture</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{summary.averages.avg_soil_moisture}%</p>
          <p className="text-[11px] text-slate-500">Last {summary.averages.samples_analyzed} samples</p>
        </div>
        <div className="agri-card p-4">
          <p className="text-xs text-slate-500">Logged Events</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">
            {r.total_irrigation_events} / {r.sensor_readings_count}
          </p>
          <p className="text-[11px] text-slate-500">Irrigation runs / Sensor frames</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="agri-card p-5">
          <h2 className="font-semibold text-slate-900 mb-3">Water Usage vs Flood Baseline (Estimated)</h2>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={waterComparison}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="Liters" fill="#15803d" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="agri-card p-5 space-y-3">
          <h2 className="font-semibold text-slate-900">Resource Optimization Findings</h2>
          <ul className="space-y-2 text-xs text-slate-700">
            {r.recommendations_summary.map((item, idx) => (
              <li key={idx} className="rounded-xl bg-emerald-50 border border-emerald-100 p-3">
                {item}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
