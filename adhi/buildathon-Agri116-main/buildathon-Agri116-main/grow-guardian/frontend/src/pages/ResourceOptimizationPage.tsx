import { useEffect, useState } from "react";
import { Leaf } from "lucide-react";
import { api } from "../lib/api";
import type { ResourceOptimizationReport } from "../types/growGuardian";

export function ResourceOptimizationPage() {
  const [report, setReport] = useState<ResourceOptimizationReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getResourceOptimization()
      .then(setReport)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load resource optimization."));
  }, []);

  if (!report) {
    return <div className="gg-card p-6 text-sm">{error || "Loading resource metrics..."}</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
          <Leaf className="h-5 w-5 text-emerald-700" /> Sustainable Resource Optimization
        </h1>
        <p className="text-xs text-slate-600">{report.transparency_note}</p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="gg-card p-4">
          <p className="text-xs text-slate-500">Water Consumption</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{report.water_consumption_liters.toLocaleString()} L</p>
        </div>
        <div className="gg-card p-4">
          <p className="text-xs text-slate-500">Est. Saved vs Flood</p>
          <p className="text-2xl font-bold text-emerald-800 mt-1">
            {report.water_saved_vs_flood_liters.toLocaleString()} L
          </p>
        </div>
        <div className="gg-card p-4">
          <p className="text-xs text-slate-500">Irrigation Frequency</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{report.irrigation_frequency} runs</p>
        </div>
        <div className="gg-card p-4">
          <p className="text-xs text-slate-500">Pump Operating Duration</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{report.pump_operating_minutes} min</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="gg-card p-5 space-y-3">
          <h2 className="font-semibold text-sm text-slate-900">
            Estimated Fertilizer Requirements ({report.current_crop})
          </h2>
          <p className="text-xs text-slate-600">
            Soil Condition: <strong className="text-emerald-900">{report.soil_condition}</strong>
          </p>
          <div className="space-y-2.5 text-xs">
            {report.fertilizer_requirements.map((f) => (
              <div key={f.nutrient} className="rounded-xl border border-emerald-100 p-3 space-y-1">
                <div className="flex justify-between items-center">
                  <span className="font-bold text-slate-900">{f.nutrient}</span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                      f.status === "deficient"
                        ? "bg-red-100 text-red-700"
                        : f.status === "excess"
                        ? "bg-amber-100 text-amber-800"
                        : "bg-emerald-100 text-emerald-800"
                    }`}
                  >
                    {f.status}
                  </span>
                </div>
                <p className="text-slate-600">
                  Current: {f.current_mg_kg} mg/kg · Target: {f.target_mg_kg} mg/kg
                </p>
                <p className="text-emerald-800">
                  Est. Dosage: <strong>{f.estimated_farm_dosage_kg} kg</strong> ({f.estimated_product}) · Organic:{" "}
                  {f.organic_alternative}
                </p>
              </div>
            ))}
          </div>
        </div>

        <div className="gg-card p-5 space-y-3">
          <h2 className="font-semibold text-sm text-slate-900">AI Sustainability & Waste-Reduction Suggestions</h2>
          <ul className="space-y-2.5 text-xs text-slate-700">
            {report.ai_suggestions.map((tip, i) => (
              <li key={i} className="rounded-xl bg-emerald-50 border border-emerald-100 p-3.5">
                {tip}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
