import { useEffect, useState } from "react";
import { Sparkles, Wheat } from "lucide-react";
import { api } from "../lib/api";
import type { CropModelInfo, CropRecommendation, Farm } from "../types/agri";

interface CropRecommendationPageProps {
  farm: Farm;
}

export function CropRecommendationPage({ farm }: CropRecommendationPageProps) {
  const [form, setForm] = useState({
    nitrogen: 80,
    phosphorus: 48,
    potassium: 40,
    temperature: 25.0,
    humidity: 78.0,
    soil_ph: 6.5,
    rainfall: 190.0,
  });
  const [modelInfo, setModelInfo] = useState<CropModelInfo | null>(null);
  const [result, setResult] = useState<CropRecommendation | null>(null);
  const [history, setHistory] = useState<CropRecommendation[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.getCropModelInfo(),
      api.getCropHistory(farm.id),
      api.getLatestSensor(farm.id).catch(() => null),
    ]).then(([info, hist, sensor]) => {
      setModelInfo(info);
      setHistory(hist);
      if (sensor) {
        setForm({
          nitrogen: sensor.nitrogen,
          phosphorus: sensor.phosphorus,
          potassium: sensor.potassium,
          temperature: sensor.temperature,
          humidity: sensor.humidity,
          soil_ph: sensor.soil_ph,
          rainfall: sensor.rainfall_mm,
        });
      }
    });
  }, [farm.id]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const rec = await api.recommendCrop({ farm_id: farm.id, ...form });
      setResult(rec);
      const updated = await api.getCropHistory(farm.id);
      setHistory(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Prediction failed.");
    } finally {
      setLoading(false);
    }
  };

  const applyLatestSensor = async () => {
    try {
      const sensor = await api.getLatestSensor(farm.id);
      setForm({
        nitrogen: sensor.nitrogen,
        phosphorus: sensor.phosphorus,
        potassium: sensor.potassium,
        temperature: sensor.temperature,
        humidity: sensor.humidity,
        soil_ph: sensor.soil_ph,
        rainfall: sensor.rainfall_mm,
      });
    } catch {
      setError("Could not load latest sensor reading.");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Wheat className="h-5 w-5 text-emerald-700" /> AI Crop Recommendation (Scikit-learn ML)
          </h1>
          <p className="text-xs text-slate-600">
            {modelInfo
              ? `Trained ${modelInfo.model_version} · Accuracy ${(modelInfo.accuracy * 100).toFixed(2)}% on ${
                  modelInfo.dataset_samples
                } samples (${modelInfo.supported_crops.length} crops)`
              : "Loading ML model metadata..."}
          </p>
        </div>

        <button
          type="button"
          onClick={applyLatestSensor}
          className="px-3.5 py-2 rounded-xl border border-emerald-200 bg-white hover:bg-emerald-50 text-xs font-semibold text-emerald-900 cursor-pointer"
        >
          Sync Latest Farm Sensor Values
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <form onSubmit={handleSubmit} className="agri-card p-5 space-y-4">
          <h2 className="font-semibold text-slate-900">Soil & Environmental Parameters</h2>
          <div className="grid grid-cols-2 gap-3">
            {[
              { key: "nitrogen", label: "Nitrogen (N mg/kg)", step: 1, min: 0, max: 300 },
              { key: "phosphorus", label: "Phosphorus (P mg/kg)", step: 1, min: 0, max: 300 },
              { key: "potassium", label: "Potassium (K mg/kg)", step: 1, min: 0, max: 350 },
              { key: "soil_ph", label: "Soil pH", step: 0.1, min: 0, max: 14 },
              { key: "temperature", label: "Temperature (°C)", step: 0.5, min: -10, max: 60 },
              { key: "humidity", label: "Humidity (%)", step: 1, min: 0, max: 100 },
              { key: "rainfall", label: "Rainfall (mm)", step: 1, min: 0, max: 1000 },
            ].map((field) => (
              <div key={field.key}>
                <label className="block text-xs font-semibold text-slate-700 mb-1">{field.label}</label>
                <input
                  type="number"
                  step={field.step}
                  min={field.min}
                  max={field.max}
                  required
                  value={form[field.key as keyof typeof form]}
                  onChange={(e) => setForm({ ...form, [field.key]: Number(e.target.value) })}
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
                />
              </div>
            ))}
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer"
          >
            <Sparkles className="h-4 w-4" />
            {loading ? "Evaluating ML Model..." : "Predict Optimal Crop"}
          </button>
        </form>

        <div className="agri-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-slate-900">ML Prediction Output</h2>
            <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
              Estimated (ML Model)
            </span>
          </div>

          {!result ? (
            <div className="rounded-xl bg-emerald-50/70 border border-emerald-100 p-6 text-sm text-emerald-900">
              Adjust soil NPK & climate inputs and click <strong>Predict Optimal Crop</strong> to run the trained
              RandomForest classifier.
            </div>
          ) : (
            <div className="space-y-4">
              <div className="rounded-2xl bg-emerald-900 text-white p-5 flex items-center justify-between">
                <div>
                  <p className="text-xs uppercase tracking-wider text-emerald-300">Recommended Crop</p>
                  <p className="text-3xl font-bold capitalize mt-1">{result.recommended_crop}</p>
                </div>
                <div className="text-right">
                  <p className="text-xs text-emerald-300">Confidence</p>
                  <p className="text-2xl font-bold">{result.confidence_score.toFixed(1)}%</p>
                </div>
              </div>

              <div>
                <p className="text-xs font-semibold text-slate-700 mb-2">Alternative Suitable Crops</p>
                <div className="grid grid-cols-3 gap-2">
                  {result.alternatives.map((alt) => (
                    <div key={alt.crop} className="rounded-xl border border-emerald-100 bg-emerald-50/50 p-3">
                      <p className="font-semibold text-sm capitalize text-emerald-950">{alt.crop}</p>
                      <p className="text-xs text-emerald-700 font-medium">{alt.confidence.toFixed(1)}% fit</p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-700 leading-relaxed">
                <p className="font-semibold text-slate-900 mb-1">Agronomic Explanation</p>
                {result.explanation}
              </div>
            </div>
          )}
        </div>
      </div>

      {/* History */}
      <div className="agri-card p-5">
        <h2 className="font-semibold text-slate-900 mb-3">Recent Crop Recommendations</h2>
        {history.length === 0 ? (
          <p className="text-xs text-slate-500">No predictions saved for this farm yet.</p>
        ) : (
          <div className="space-y-2">
            {history.slice(0, 6).map((h, idx) => (
              <div
                key={h.id ?? idx}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-100 px-4 py-2.5 text-xs"
              >
                <div>
                  <span className="font-bold capitalize text-emerald-900">{h.recommended_crop}</span>{" "}
                  <span className="text-slate-600">({h.confidence_score.toFixed(1)}%)</span>
                  <p className="text-slate-500 mt-0.5">{h.explanation}</p>
                </div>
                <span className="text-slate-400">
                  {h.created_at ? new Date(h.created_at).toLocaleString() : ""}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
