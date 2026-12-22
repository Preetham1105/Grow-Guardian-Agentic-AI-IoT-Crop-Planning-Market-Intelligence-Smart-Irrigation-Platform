import { useEffect, useState } from "react";
import { FlaskConical, Leaf, RefreshCw } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import type { Farm, FertilizerAnalysis } from "../types/agri";

interface FertilizerManagementPageProps {
  farm: Farm;
}

export function FertilizerManagementPage({ farm }: FertilizerManagementPageProps) {
  const [analysis, setAnalysis] = useState<FertilizerAnalysis | null>(null);
  const [cropOverride, setCropOverride] = useState(farm.current_crop);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (crop?: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.analyzeFertilizer(farm.id, crop || cropOverride);
      setAnalysis(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to run fertilizer analysis.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setCropOverride(farm.current_crop);
    runAnalysis(farm.current_crop);
  }, [farm.id, farm.current_crop]);

  const chartData =
    analysis?.nutrient_statuses.map((n) => ({
      name: n.nutrient,
      Current: n.measured_or_input_mg_kg,
      Target: n.target_mg_kg,
    })) || [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-emerald-700" /> Fertilizer & Resource Optimization
          </h1>
          <p className="text-xs text-slate-600">
            Compares latest soil NPK readings against crop targets to eliminate over-fertilization and nutrient runoff.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <input
            type="text"
            value={cropOverride}
            onChange={(e) => setCropOverride(e.target.value)}
            placeholder="Crop name (e.g. rice)"
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          />
          <button
            type="button"
            onClick={() => runAnalysis(cropOverride)}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Analyze NPK
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {analysis && (
        <>
          <div className="rounded-xl bg-amber-50 border border-amber-200 px-4 py-2.5 text-xs text-amber-900">
            <strong>Transparency Notice:</strong> {analysis.data_type_note}
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="agri-card p-5">
              <h2 className="font-semibold text-slate-900 mb-3">
                Current vs Target NPK (<span className="capitalize">{analysis.crop_name}</span>)
              </h2>
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar dataKey="Current" fill="#15803d" radius={[6, 6, 0, 0]} />
                    <Bar dataKey="Target" fill="#86efac" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="agri-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-slate-900">Nutrient Status & Deficiency Alerts</h2>
                <span className="text-xs font-bold text-emerald-700">
                  Est. Wastage Cut: {analysis.estimated_wastage_reduction_pct}%
                </span>
              </div>

              <div className="space-y-2.5">
                {analysis.nutrient_statuses.map((st) => (
                  <div
                    key={st.nutrient}
                    className="flex items-center justify-between rounded-xl border border-emerald-100 p-3 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-slate-900">{st.nutrient}</p>
                      <p className="text-slate-500">
                        Current: {st.measured_or_input_mg_kg} mg/kg ({st.data_source}) · Target: {st.target_mg_kg} mg/kg
                      </p>
                    </div>
                    <span
                      className={`px-2.5 py-0.5 rounded-full font-semibold uppercase text-[11px] ${
                        st.status === "deficient"
                          ? "bg-red-100 text-red-700"
                          : st.status === "excess"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      {st.status}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="agri-card p-5 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="font-semibold text-slate-900">Recommended Fertilizer Plan</h2>
                <span className="text-[11px] px-2 py-0.5 rounded-full bg-amber-100 text-amber-800 font-semibold">
                  Estimated Dosages
                </span>
              </div>
              {analysis.recommendations.length === 0 ? (
                <p className="text-xs text-emerald-800 bg-emerald-50 rounded-xl p-4">
                  No nutrient deficiencies detected for {analysis.crop_name}. Skip fertilizer application to save cost
                  and prevent runoff.
                </p>
              ) : (
                <div className="space-y-3">
                  {analysis.recommendations.map((rec) => (
                    <div key={rec.nutrient} className="rounded-xl border border-emerald-100 p-3.5 text-xs space-y-1">
                      <p className="font-bold text-emerald-900">
                        {rec.nutrient} → {rec.product_suggestion}
                      </p>
                      <p className="text-slate-700">
                        Dosage: <strong>{rec.dosage_kg_per_hectare} kg/ha</strong> (Total for {analysis.area_hectares} ha:{" "}
                        <strong>{rec.total_farm_kg} kg</strong>)
                      </p>
                      <p className="text-emerald-700">
                        <Leaf className="h-3 w-3 inline mr-1" /> Organic option: {rec.organic_alternative}
                      </p>
                      <p className="text-slate-500">Timing: {rec.application_timing}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="agri-card p-5 space-y-3">
              <h2 className="font-semibold text-slate-900">Wastage Reduction Suggestions</h2>
              <ul className="space-y-2 text-xs text-slate-700">
                {analysis.wastage_reduction_tips.map((tip, i) => (
                  <li key={i} className="rounded-xl bg-emerald-50/70 border border-emerald-100 p-3">
                    {tip}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
