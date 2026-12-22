import { useEffect, useState } from "react";
import { Sparkles, Wheat } from "lucide-react";
import { api } from "../lib/api";
import type { CropSelectionResponse } from "../types/growGuardian";

export function CropRecommendationPage() {
  const [form, setForm] = useState({
    location: "Mandya, Karnataka",
    preferred_market: "Mandya",
    soil_ph: 6.5,
    temperature: 28.0,
    humidity: 65.0,
    soil_moisture: 44.0,
    rainfall: 75.0,
    nitrogen: 85.0,
    phosphorus: 52.0,
    potassium: 56.0,
    water_availability: "Medium" as "Low" | "Medium" | "High",
    area_hectares: 2.0,
  });
  const [result, setResult] = useState<CropSelectionResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getSettings(), api.getLatestSensor()]).then(([settingsRes, sensorRes]) => {
      const f = settingsRes.farm;
      const s = sensorRes.reading;
      setForm((prev) => ({
        ...prev,
        location: f.location,
        preferred_market: f.preferred_market,
        water_availability: f.water_availability,
        area_hectares: f.area_hectares,
        soil_ph: s ? s.soil_ph : prev.soil_ph,
        temperature: s ? s.temperature : prev.temperature,
        humidity: s ? s.humidity : prev.humidity,
        soil_moisture: s ? s.soil_moisture : prev.soil_moisture,
        rainfall: s ? s.rainfall_mm : prev.rainfall,
        nitrogen: s ? s.nitrogen : prev.nitrogen,
        phosphorus: s ? s.phosphorus : prev.phosphorus,
        potassium: s ? s.potassium : prev.potassium,
      }));
    });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const rec = await api.recommendCrop({ farm_id: "farm-mandya-01", ...form });
      setResult(rec);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Crop selection failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
          <Wheat className="h-5 w-5 text-emerald-700" /> Agentic AI Crop Selection (Soil + Water + Market Profit)
        </h1>
        <p className="text-xs text-slate-600">
          Jointly evaluates agricultural suitability (Scikit-learn + water constraints) AND Karnataka market price trends,
          cultivation costs, expected yield, and estimated net profit.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <form onSubmit={handleSubmit} className="gg-card p-5 lg:col-span-2 space-y-3 text-xs">
          <h2 className="font-semibold text-sm text-slate-900">Field & Market Inputs</h2>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Location</label>
              <input
                type="text"
                value={form.location}
                onChange={(e) => setForm({ ...form, location: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Target Mandi</label>
              <select
                value={form.preferred_market}
                onChange={(e) => setForm({ ...form, preferred_market: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              >
                <option value="Mandya">Mandya</option>
                <option value="Binny Mill">Bengaluru</option>
                <option value="Mysuru">Mysuru</option>
                <option value="Kolar">Kolar</option>
                <option value="Hubballi">Hubballi</option>
                <option value="Belagavi">Belagavi</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Soil pH</label>
              <input
                type="number"
                step="0.1"
                value={form.soil_ph}
                onChange={(e) => setForm({ ...form, soil_ph: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Temperature (°C)</label>
              <input
                type="number"
                step="0.5"
                value={form.temperature}
                onChange={(e) => setForm({ ...form, temperature: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Humidity (%)</label>
              <input
                type="number"
                value={form.humidity}
                onChange={(e) => setForm({ ...form, humidity: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Soil Moisture (%)</label>
              <input
                type="number"
                value={form.soil_moisture}
                onChange={(e) => setForm({ ...form, soil_moisture: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Water Availability</label>
              <select
                value={form.water_availability}
                onChange={(e) => setForm({ ...form, water_availability: e.target.value as "Low" | "Medium" | "High" })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              >
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
              </select>
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Plot Area (ha)</label>
              <input
                type="number"
                step="0.2"
                min="0.2"
                value={form.area_hectares}
                onChange={(e) => setForm({ ...form, area_hectares: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Rainfall (mm)</label>
              <input
                type="number"
                value={form.rainfall}
                onChange={(e) => setForm({ ...form, rainfall: Number(e.target.value) })}
                className="w-full rounded-xl border border-slate-200 px-3 py-2"
              />
            </div>
            <div>
              <label className="block font-semibold text-slate-700 mb-1">Nitrogen / P / K</label>
              <div className="flex gap-1">
                <input
                  type="number"
                  value={form.nitrogen}
                  onChange={(e) => setForm({ ...form, nitrogen: Number(e.target.value) })}
                  className="w-1/3 rounded-lg border border-slate-200 px-2 py-2"
                />
                <input
                  type="number"
                  value={form.phosphorus}
                  onChange={(e) => setForm({ ...form, phosphorus: Number(e.target.value) })}
                  className="w-1/3 rounded-lg border border-slate-200 px-2 py-2"
                />
                <input
                  type="number"
                  value={form.potassium}
                  onChange={(e) => setForm({ ...form, potassium: Number(e.target.value) })}
                  className="w-1/3 rounded-lg border border-slate-200 px-2 py-2"
                />
              </div>
            </div>
          </div>

          {error && <div className="rounded-xl bg-red-50 border border-red-200 p-2.5 text-red-700">{error}</div>}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white font-semibold flex items-center justify-center gap-2 cursor-pointer"
          >
            <Sparkles className="h-4 w-4" />
            {loading ? "Evaluating Agronomy & Market Trends..." : "Recommend Profitable Vegetable"}
          </button>
        </form>

        <div className="lg:col-span-3 space-y-5">
          {!result ? (
            <div className="gg-card p-6 text-sm text-emerald-900">
              Click <strong>Recommend Profitable Vegetable</strong> to compute suitability, harvest duration, water
              demand, cultivation cost, revenue, and estimated profit across all 12 Karnataka vegetables.
            </div>
          ) : (
            <>
              <div className="gg-card p-5 space-y-4">
                <div className="rounded-2xl bg-[#0D3B26] text-white p-5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-xs uppercase tracking-wider text-emerald-300">Best Recommended Vegetable</p>
                    <h2 className="text-3xl font-bold mt-1">{result.best_vegetable.vegetable}</h2>
                    <p className="text-xs text-emerald-200 mt-1">
                      Harvest: {result.best_vegetable.estimated_harvest_days} days · Water Need:{" "}
                      {result.best_vegetable.water_requirement_level}
                    </p>
                  </div>
                  <div className="text-right">
                    <p className="text-xs text-emerald-300">Agri Suitability</p>
                    <p className="text-2xl font-bold">{result.best_vegetable.agricultural_suitability_score}%</p>
                    <p className="text-xs text-emerald-200">Combined Score: {result.best_vegetable.combined_score}</p>
                  </div>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-xs">
                  <div className="rounded-xl bg-emerald-50 p-3">
                    <p className="text-slate-500">Market Price ({result.market_name})</p>
                    <p className="font-bold text-sm text-emerald-950">
                      ₹{result.best_vegetable.current_modal_price_quintal.toLocaleString()}/qtl
                    </p>
                    <p className="text-[10px] text-slate-500">
                      Trend: {result.best_vegetable.historical_price_trend} ({result.best_vegetable.trend_pct_30d >= 0 ? "+" : ""}
                      {result.best_vegetable.trend_pct_30d}%)
                    </p>
                  </div>
                  <div className="rounded-xl bg-emerald-50 p-3">
                    <p className="text-slate-500">Expected Yield (Est.)</p>
                    <p className="font-bold text-sm text-slate-900">
                      {result.best_vegetable.expected_yield_quintals} quintals
                    </p>
                    <p className="text-[10px] text-slate-500">
                      Water: {(result.best_vegetable.water_requirement_liters_cycle / 1000000).toFixed(2)} ML/cycle
                    </p>
                  </div>
                  <div className="rounded-xl bg-amber-50 p-3">
                    <p className="text-slate-500">Est. Cultivation Cost</p>
                    <p className="font-bold text-sm text-amber-900">
                      ₹{result.best_vegetable.estimated_cultivation_cost_inr.toLocaleString()}
                    </p>
                  </div>
                  <div className="rounded-xl bg-sky-50 p-3">
                    <p className="text-slate-500">Est. Revenue</p>
                    <p className="font-bold text-sm text-sky-900">
                      ₹{result.best_vegetable.estimated_revenue_inr.toLocaleString()}
                    </p>
                  </div>
                  <div className="rounded-xl bg-emerald-100 p-3 col-span-2">
                    <p className="text-emerald-900 font-semibold">Estimated Net Profit</p>
                    <p className="font-bold text-lg text-emerald-950">
                      ₹{result.best_vegetable.estimated_profit_inr.toLocaleString()}
                    </p>
                  </div>
                </div>

                <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-700">
                  <p className="font-semibold text-slate-900 mb-1">Agentic Reasoning</p>
                  {result.best_vegetable.explanation}
                </div>

                {result.estimate_disclaimer && (
                  <p className="text-[11px] text-amber-900 bg-amber-50 border border-amber-200 rounded-xl p-2.5">
                    {result.estimate_disclaimer}
                  </p>
                )}
              </div>

              <div className="gg-card p-5 space-y-3">
                <h3 className="font-semibold text-sm text-slate-900">Alternative Suitable Vegetables</h3>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                  {result.alternatives.map((alt) => (
                    <div key={alt.vegetable} className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-3 space-y-1">
                      <p className="font-bold text-sm text-emerald-950">{alt.vegetable}</p>
                      <p className="text-slate-600">Suitability: {alt.agricultural_suitability_score}%</p>
                      <p className="text-slate-600">Price: ₹{alt.current_modal_price_quintal.toLocaleString()}/qtl</p>
                      <p className="text-emerald-800 font-semibold">
                        Est. Profit: ₹{alt.estimated_profit_inr.toLocaleString()}
                      </p>
                      <p className="text-[11px] text-slate-500">Harvest: {alt.estimated_harvest_days}d · Water: {alt.water_requirement_level}</p>
                    </div>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
