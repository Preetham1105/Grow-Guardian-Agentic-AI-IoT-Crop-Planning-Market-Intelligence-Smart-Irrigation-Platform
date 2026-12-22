import { useEffect, useState } from "react";
import { ArrowDownRight, ArrowUpRight, TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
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
import type { MarketAnalyticsResponse, PricePredictionResponse } from "../types/growGuardian";

const VEGETABLES = [
  "Tomato", "Onion", "Potato", "Cabbage", "Cauliflower", "Carrot",
  "Beans", "Brinjal", "Chilli", "Cucumber", "Capsicum", "Ladies Finger",
];

export function PriceAnalyticsPage() {
  const [vegetable, setVegetable] = useState("Tomato");
  const [market, setMarket] = useState("Mandya");
  const [period, setPeriod] = useState<"daily" | "weekly" | "monthly">("daily");
  const [days, setDays] = useState(30);
  const [analytics, setAnalytics] = useState<MarketAnalyticsResponse | null>(null);
  const [prediction, setPrediction] = useState<PricePredictionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([
      api.getMarketAnalytics(vegetable, market, period, days),
      api.getPricePredictions(vegetable, market),
    ])
      .then(([a, p]) => {
        setAnalytics(a);
        setPrediction(p);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load analytics."));
  }, [vegetable, market, period, days]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <TrendingUp className="h-5 w-5 text-emerald-700" /> Price Analytics, Graphs & ML Forecasts
          </h1>
          <p className="text-xs text-slate-600">
            Daily, weekly, and monthly price history plus Scikit-learn 7/15/30-day trend projections.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={vegetable}
            onChange={(e) => setVegetable(e.target.value)}
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          >
            {VEGETABLES.map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>

          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          >
            <option value="Mandya">Mandya</option>
            <option value="Binny Mill">Bengaluru</option>
            <option value="Mysuru">Mysuru</option>
            <option value="Kolar">Kolar</option>
            <option value="Hubballi">Hubballi</option>
            <option value="Belagavi">Belagavi</option>
          </select>

          <select
            value={period}
            onChange={(e) => setPeriod(e.target.value as "daily" | "weekly" | "monthly")}
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          >
            <option value="daily">Daily View</option>
            <option value="weekly">Weekly Comparison</option>
            <option value="monthly">Monthly Trend</option>
          </select>

          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          >
            <option value={14}>Last 14 Days</option>
            <option value={30}>Last 30 Days</option>
            <option value={45}>Last 45 Days</option>
          </select>
        </div>
      </div>

      {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>}

      {analytics && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="gg-card p-4">
              <p className="text-xs text-slate-500">Highest Priced Vegetable</p>
              <p className="text-xl font-bold text-emerald-900 mt-1">
                {analytics.highest_priced?.vegetable} · ₹{analytics.highest_priced?.latest_modal_price.toLocaleString()}
              </p>
            </div>
            <div className="gg-card p-4">
              <p className="text-xs text-slate-500">Lowest Priced Vegetable</p>
              <p className="text-xl font-bold text-slate-900 mt-1">
                {analytics.lowest_priced?.vegetable} · ₹{analytics.lowest_priced?.latest_modal_price.toLocaleString()}
              </p>
            </div>
            <div className="gg-card p-4">
              <p className="text-xs text-slate-500">Selected Vegetable Trend</p>
              <p className="text-xl font-bold text-emerald-800 mt-1 capitalize">
                {prediction?.trend_direction || "stable"}
              </p>
            </div>
            <div className="gg-card p-4">
              <p className="text-xs text-slate-500">ML Forecast Confidence (R²)</p>
              <p className="text-xl font-bold text-slate-900 mt-1">
                {prediction?.sufficient_history ? `${prediction.confidence_r2} (MAE ±₹${prediction.mae_rupees})` : "N/A"}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <div className="gg-card p-5">
              <h2 className="font-semibold text-sm text-slate-900 mb-3">
                {vegetable} Historical Movement ({period}, {market})
              </h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={analytics.series}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Line type="monotone" dataKey="modal_price" name="Modal ₹/qtl" stroke="#15803d" strokeWidth={2.5} />
                    <Line type="monotone" dataKey="max_price" name="Max ₹/qtl" stroke="#d97706" strokeDasharray="4 4" />
                    <Line type="monotone" dataKey="min_price" name="Min ₹/qtl" stroke="#0284c7" strokeDasharray="4 4" />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="gg-card p-5">
              <h2 className="font-semibold text-sm text-slate-900 mb-3">
                Multi-Vegetable Comparison ({market})
              </h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={analytics.comparison}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="vegetable" tick={{ fontSize: 9 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="latest_modal_price" name="Latest Modal (₹/qtl)" fill="#15803d" radius={[5, 5, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        </>
      )}

      {/* ML 7 / 15 / 30 Day Predictions */}
      {prediction && (
        <div className="gg-card p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-semibold text-sm text-slate-900">
                Scikit-learn Price Forecast for {prediction.vegetable} ({prediction.market_name})
              </h2>
              <p className="text-xs text-slate-500">
                Model: {prediction.model_name} · History points used: {prediction.history_points_used}
              </p>
            </div>
            <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-900">
              Statistical Estimate (Not Guaranteed)
            </span>
          </div>

          {!prediction.sufficient_history ? (
            <p className="text-xs text-amber-800 bg-amber-50 p-4 rounded-xl">{prediction.disclaimer}</p>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                {prediction.horizons.map((h) => (
                  <div key={h.horizon_days} className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-4 text-xs">
                    <p className="font-semibold text-slate-600">Next {h.horizon_days} Days Estimate</p>
                    <p className="text-2xl font-bold text-emerald-950 mt-1">
                      ₹{h.predicted_modal_price.toLocaleString()} / qtl
                    </p>
                    <p className="text-slate-600 mt-1">
                      Band: ₹{h.lower_bound_price.toLocaleString()} – ₹{h.upper_bound_price.toLocaleString()}
                    </p>
                    <p
                      className={`mt-1 font-bold flex items-center gap-1 ${
                        h.pct_change_from_latest >= 0 ? "text-emerald-700" : "text-red-600"
                      }`}
                    >
                      {h.pct_change_from_latest >= 0 ? (
                        <ArrowUpRight className="h-3.5 w-3.5" />
                      ) : (
                        <ArrowDownRight className="h-3.5 w-3.5" />
                      )}
                      {h.pct_change_from_latest >= 0 ? "+" : ""}
                      {h.pct_change_from_latest}% vs latest
                    </p>
                  </div>
                ))}
              </div>
              <p className="text-xs text-amber-900 bg-amber-50 border border-amber-200 rounded-xl p-3">
                {prediction.disclaimer}
              </p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
