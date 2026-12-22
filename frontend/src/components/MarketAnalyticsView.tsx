import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, BarChart3, TrendingDown, TrendingUp } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchMandiAnalytics,
  fetchMandiCommodities,
  fetchRegionalDistribution,
  fetchVegetableCards,
} from "../services/api";
import type {
  MandiAnalyticsResponse,
  MandiCommoditySummary,
  RegionalDistributionResponse,
  VegetableCardData,
} from "../types/growGuardian";

interface MarketAnalyticsViewProps {
  initialCommodity?: string;
  defaultDistrict?: string;
}

export default function MarketAnalyticsView({
  initialCommodity = "Tomato",
  defaultDistrict = "Mandya",
}: MarketAnalyticsViewProps) {
  const [commodity, setCommodity] = useState(initialCommodity);
  const [days, setDays] = useState<7 | 15 | 30>(15);
  const [district, setDistrict] = useState("");
  const [commodities, setCommodities] = useState<MandiCommoditySummary[]>([]);
  const [analytics, setAnalytics] = useState<MandiAnalyticsResponse | null>(null);
  const [vegCards, setVegCards] = useState<VegetableCardData[]>([]);
  const [highlights, setHighlights] = useState<{
    highest_priced: Record<string, unknown> | null;
    lowest_priced: Record<string, unknown> | null;
    increasing: Array<Record<string, unknown>>;
    decreasing: Array<Record<string, unknown>>;
  } | null>(null);
  const [chartType, setChartType] = useState<"bar" | "line" | "area">("bar");
  const [selectedCompare, setSelectedCompare] = useState<string[]>([]);
  const [regionalDist, setRegionalDist] = useState<RegionalDistributionResponse | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setCommodity(initialCommodity);
  }, [initialCommodity]);

  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      const [commRes, anaRes, cardsRes, distRes] = await Promise.all([
        fetchMandiCommodities("Karnataka"),
        fetchMandiAnalytics({
          commodity,
          state: "Karnataka",
          district: district || undefined,
          days,
        }),
        fetchVegetableCards({ state: "Karnataka", district: district || undefined }),
        fetchRegionalDistribution("Karnataka", district || defaultDistrict || "Mandya"),
      ]);
      setCommodities(commRes.commodities || []);
      setAnalytics(anaRes);
      setRegionalDist(distRes);
      const cards = cardsRes.cards || [];
      setVegCards(cards);
      setHighlights(cardsRes.highlights || null);
      if (selectedCompare.length === 0 && cards.length > 0) {
        setSelectedCompare(cards.slice(0, 6).map((c) => c.vegetable));
      }
    } catch {
      // Keep graceful empty message
    } finally {
      setLoading(false);
    }
  }, [commodity, district, days, defaultDistrict]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const combinedTrendData = React.useMemo(() => {
    if (!analytics) return [];
    const base = analytics.daily_series.map((d) => ({
      date: d.date,
      actual_modal: d.modal_price,
      forecast_modal: null as number | null,
      min_price: d.min_price,
      max_price: d.max_price,
    }));
    if (analytics.forecast?.available && analytics.forecast.points.length > 0 && base.length > 0) {
      const lastActual = base[base.length - 1];
      base[base.length - 1] = { ...lastActual, forecast_modal: lastActual.actual_modal };
      for (const pt of analytics.forecast.points) {
        base.push({
          date: pt.date,
          actual_modal: null as unknown as number,
          forecast_modal: pt.predicted_modal_price,
          min_price: null as unknown as number,
          max_price: null as unknown as number,
        });
      }
    }
    return base;
  }, [analytics]);

  const vegCompareData = vegCards
    .filter((c) => selectedCompare.length === 0 || selectedCompare.includes(c.vegetable))
    .map((c) => ({
      name: c.vegetable.split("(")[0],
      price_per_kg: c.price_per_kg,
      modal_price: c.modal_price,
    }));

  const isUp = (analytics?.change_percent ?? 0) >= 0;

  const toggleCompareVeg = (veg: string) => {
    setSelectedCompare((prev) =>
      prev.includes(veg) ? (prev.length > 1 ? prev.filter((x) => x !== veg) : prev) : [...prev, veg]
    );
  };

  return (
    <div className="space-y-5">
      {/* Controls & KPI Summary */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-[#276B4E]" />
              <h2 className="text-lg font-extrabold text-[#17251D]">
                Market Price Analytics &amp; ML Trend Projection
              </h2>
            </div>
            <p className="mt-1 text-xs text-[#77857B]">
              Multi-date Karnataka APMC analysis separated strictly from Scikit-learn forecast estimates
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <select
              value={commodity}
              onChange={(e) => setCommodity(e.target.value)}
              aria-label="Select commodity"
              className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]"
            >
              {(commodities.length > 0 ? commodities : [{ commodity: "Tomato" } as MandiCommoditySummary]).map((c) => (
                <option key={c.commodity} value={c.commodity}>
                  {c.commodity}
                </option>
              ))}
            </select>

            <input
              type="text"
              value={district}
              placeholder="Filter district (e.g. Mandya)"
              onChange={(e) => setDistrict(e.target.value)}
              className="w-44 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs text-[#17251D]"
            />

            <div className="inline-flex rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-1">
              {([7, 15, 30] as const).map((win) => (
                <button
                  key={win}
                  type="button"
                  onClick={() => setDays(win)}
                  className={`rounded-lg px-2.5 py-1 text-xs font-semibold ${
                    days === win ? "bg-[#276B4E] text-white" : "text-[#77857B] hover:text-[#17251D]"
                  }`}
                >
                  {win}d
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Period Metrics */}
        {analytics && (
          <div className="mt-4 grid grid-cols-2 gap-3 border-t border-[#E9E8DC] pt-4 sm:grid-cols-5">
            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Latest Rate</span>
              <p className="mt-1 font-mono text-lg font-extrabold text-[#0B3022] tabular-nums">
                {analytics.latest_price_per_kg ? `₹${analytics.latest_price_per_kg.toFixed(2)}/kg` : "--"}
              </p>
              <span className="text-[11px] text-[#77857B]">{analytics.latest_date || "No date"}</span>
            </div>

            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Day Change</span>
              <p
                className={`mt-1 flex items-center gap-1 font-mono text-lg font-extrabold tabular-nums ${
                  isUp ? "text-[#276B4E]" : "text-[#EF4444]"
                }`}
              >
                {analytics.change_percent !== null ? (
                  <>
                    {isUp ? <TrendingUp className="h-4 w-4" /> : <TrendingDown className="h-4 w-4" />}
                    {analytics.change_percent > 0 ? "+" : ""}
                    {analytics.change_percent}%
                  </>
                ) : (
                  "--"
                )}
              </p>
              <span className="text-[11px] text-[#77857B]">Across {analytics.available_days} active dates</span>
            </div>

            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">7-Day Average</span>
              <p className="mt-1 font-mono text-lg font-extrabold text-[#17251D] tabular-nums">
                {analytics.avg_7d_quintal ? `₹${analytics.avg_7d_quintal.toLocaleString()}` : "--"}
              </p>
              <span className="text-[11px] text-[#77857B]">per quintal</span>
            </div>

            <div className="rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Period Avg</span>
              <p className="mt-1 font-mono text-lg font-extrabold text-[#17251D] tabular-nums">
                {analytics.avg_30d_quintal ? `₹${analytics.avg_30d_quintal.toLocaleString()}` : "--"}
              </p>
              <span className="text-[11px] text-[#77857B]">{days}d window</span>
            </div>

            <div className="col-span-2 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3 sm:col-span-1">
              <span className="text-[11px] font-semibold uppercase text-[#77857B]">Volatility (SD)</span>
              <p className="mt-1 font-mono text-lg font-extrabold text-[#17251D] tabular-nums">
                {analytics.volatility_std !== null ? `₹${analytics.volatility_std.toFixed(0)}` : "--"}
              </p>
              <span className="text-[11px] text-[#77857B]">Spread across markets</span>
            </div>
          </div>
        )}
      </section>

      {loading ? (
        <div className="gg-card flex h-72 items-center justify-center text-sm text-[#77857B]">
          Querying historical Mandi dates and running Scikit-learn analytics...
        </div>
      ) : (
        <>
          {/* Regional Oversupply & Crop Distribution Summary Banner */}
          {regionalDist && regionalDist.distribution.length > 0 && (
            <section className="gg-card p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-extrabold text-[#17251D]">
                    Regional Farmer Supply &amp; Saturation Mix ({regionalDist.region_label})
                  </h3>
                  <p className="text-[11px] text-[#77857B]">
                    Over-concentrated acreage alerts indicate higher harvest-window oversupply risk across {regionalDist.total_registered_farmers} farmers
                  </p>
                </div>
                {regionalDist.saturation_alerts.length > 0 && (
                  <span className="gg-badge border border-amber-300 bg-amber-50 text-amber-900">
                    <AlertTriangle className="h-3.5 w-3.5 text-[#F59E0B]" />
                    {regionalDist.saturation_alerts.map((a) => `${a.crop_name} ${a.share_pct}%`).join(", ")}
                  </span>
                )}
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                {regionalDist.distribution.map((d) => (
                  <span
                    key={d.crop_name}
                    className={`gg-badge border ${
                      d.status === "Oversaturated"
                        ? "border-red-200 bg-red-50 text-[#EF4444]"
                        : d.status === "Trending"
                          ? "border-amber-200 bg-amber-50 text-amber-800"
                          : "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
                    }`}
                  >
                    {d.crop_name}: {d.share_pct}% ({d.registered_farmers}) &bull; {d.status}
                  </span>
                ))}
              </div>
            </section>
          )}

          {/* Historical Trend + Guarded Forecast Chart */}
          <section className="gg-card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-bold text-[#17251D]">
                  Historical Daily Modal Price vs ML Trend Forecast ({commodity})
                </h3>
                <p className="text-xs text-[#77857B]">
                  Solid green line = verified historical Mandi dates; Dashed amber line = statistical estimate (never guaranteed).
                </p>
              </div>
              {analytics?.forecast && !analytics.forecast.available && (
                <span className="gg-badge bg-amber-50 text-amber-800">
                  <AlertTriangle className="h-3.5 w-3.5" />
                  {analytics.forecast.reason}
                </span>
              )}
            </div>

            {combinedTrendData.length === 0 ? (
              <div className="flex h-60 items-center justify-center rounded-xl border border-dashed border-[#E9E8DC] bg-[#F7F8F5] text-xs text-[#77857B]">
                No historical dates returned for {commodity}.
              </div>
            ) : (
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <ComposedChart data={combinedTrendData} margin={{ top: 10, right: 16, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                    <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                    <Legend wrapperStyle={{ fontSize: "12px" }} />
                    <Line
                      type="monotone"
                      dataKey="actual_modal"
                      name="Actual Modal (₹/qtl)"
                      stroke="#276B4E"
                      strokeWidth={2.5}
                      dot={{ r: 3.5 }}
                    />
                    <Line
                      type="monotone"
                      dataKey="forecast_modal"
                      name="ML Estimated Trend (₹/qtl)"
                      stroke="#F59E0B"
                      strokeDasharray="5 5"
                      strokeWidth={2}
                      dot={{ r: 3 }}
                    />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}

            {analytics?.forecast?.disclaimer && (
              <p className="mt-2 text-[11px] text-[#77857B]">
                Note: {analytics.forecast.disclaimer}
              </p>
            )}
          </section>

          {/* Market Comparison & Cross-Vegetable Comparison */}
          {highlights && (
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <div className="gg-card p-4">
                <span className="text-[11px] font-semibold uppercase text-[#77857B]">
                  Highest-Priced Vegetable
                </span>
                <p className="mt-1 text-base font-extrabold text-[#17251D]">
                  {highlights.highest_priced ? String(highlights.highest_priced.vegetable) : "--"}
                </p>
                <p className="font-mono text-lg font-extrabold text-[#276B4E]">
                  {highlights.highest_priced
                    ? `₹${Number(highlights.highest_priced.price_per_kg).toFixed(2)}/kg`
                    : "--"}
                </p>
                <span className="text-[11px] text-[#77857B]">
                  {highlights.highest_priced ? String(highlights.highest_priced.market) : "No record"}
                </span>
              </div>

              <div className="gg-card p-4">
                <span className="text-[11px] font-semibold uppercase text-[#77857B]">
                  Lowest-Priced Vegetable
                </span>
                <p className="mt-1 text-base font-extrabold text-[#17251D]">
                  {highlights.lowest_priced ? String(highlights.lowest_priced.vegetable) : "--"}
                </p>
                <p className="font-mono text-lg font-extrabold text-[#0B3022]">
                  {highlights.lowest_priced
                    ? `₹${Number(highlights.lowest_priced.price_per_kg).toFixed(2)}/kg`
                    : "--"}
                </p>
                <span className="text-[11px] text-[#77857B]">
                  {highlights.lowest_priced ? String(highlights.lowest_priced.market) : "No record"}
                </span>
              </div>

              <div className="gg-card p-4">
                <span className="text-[11px] font-semibold uppercase text-[#276B4E]">
                  Increasing Price Movers
                </span>
                <div className="mt-1.5 space-y-1 text-xs">
                  {highlights.increasing.length === 0 ? (
                    <span className="text-[#77857B]">No day-over-day gainers today</span>
                  ) : (
                    highlights.increasing.slice(0, 3).map((item) => (
                      <div key={String(item.vegetable)} className="flex justify-between font-semibold">
                        <span>{String(item.vegetable).split("(")[0]}</span>
                        <span className="text-[#276B4E]">+{Number(item.change_percent).toFixed(1)}%</span>
                      </div>
                    ))
                  )}
                </div>
              </div>

              <div className="gg-card p-4">
                <span className="text-[11px] font-semibold uppercase text-[#EF4444]">
                  Decreasing Price Movers
                </span>
                <div className="mt-1.5 space-y-1 text-xs">
                  {highlights.decreasing.length === 0 ? (
                    <span className="text-[#77857B]">No day-over-day declines today</span>
                  ) : (
                    highlights.decreasing.slice(0, 3).map((item) => (
                      <div key={String(item.vegetable)} className="flex justify-between font-semibold">
                        <span>{String(item.vegetable).split("(")[0]}</span>
                        <span className="text-[#EF4444]">{Number(item.change_percent).toFixed(1)}%</span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </section>
          )}

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            <section className="gg-card p-5">
              <h3 className="text-base font-bold text-[#17251D]">
                Market-Wise Comparison (Min / Modal / Max ₹/qtl)
              </h3>
              <p className="mb-3 text-xs text-[#77857B]">
                Latest reported prices across Karnataka APMC markets for {commodity}
              </p>

              {(analytics?.market_comparison?.length ?? 0) === 0 ? (
                <p className="py-12 text-center text-xs text-[#77857B]">No market breakdown available.</p>
              ) : (
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={(analytics?.market_comparison || []).slice(0, 8)} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                      <XAxis dataKey="district" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <Bar dataKey="min_price" name="Min ₹/qtl" fill="#A6D65A" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="modal_price" name="Modal ₹/qtl" fill="#276B4E" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="max_price" name="Max ₹/qtl" fill="#0B3022" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </section>

            <section className="gg-card p-5">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-base font-bold text-[#17251D]">
                    Multi-Vegetable Price Comparison (₹ / kg)
                  </h3>
                  <p className="text-xs text-[#77857B]">
                    Compare selected Karnataka vegetables with Line, Bar, or Area visualization
                  </p>
                </div>
                <div className="flex rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-0.5 text-xs">
                  {(["bar", "line", "area"] as const).map((t) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setChartType(t)}
                      className={`rounded-lg px-2.5 py-1 font-semibold capitalize ${
                        chartType === t ? "bg-[#0B3022] text-white" : "text-[#77857B]"
                      }`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>

              {vegCards.length > 0 && (
                <div className="mb-3 flex flex-wrap gap-1.5">
                  {vegCards.slice(0, 10).map((c) => {
                    const active = selectedCompare.includes(c.vegetable);
                    return (
                      <button
                        key={c.vegetable}
                        type="button"
                        onClick={() => toggleCompareVeg(c.vegetable)}
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition-colors ${
                          active
                            ? "bg-[#EAF3EC] text-[#0B3022] border border-[#276B4E]"
                            : "bg-[#F7F8F5] text-[#77857B] border border-[#E9E8DC]"
                        }`}
                      >
                        {c.vegetable.split("(")[0]}
                      </button>
                    );
                  })}
                </div>
              )}

              {vegCompareData.length === 0 ? (
                <p className="py-12 text-center text-xs text-[#77857B]">No comparison records loaded.</p>
              ) : (
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    {chartType === "line" ? (
                      <LineChart data={vegCompareData} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                        <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                        <Line type="monotone" dataKey="price_per_kg" name="Modal Price (₹/kg)" stroke="#276B4E" strokeWidth={2.5} dot={{ r: 4 }} />
                      </LineChart>
                    ) : chartType === "area" ? (
                      <AreaChart data={vegCompareData} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                        <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                        <Area type="monotone" dataKey="price_per_kg" name="Modal Price (₹/kg)" stroke="#276B4E" fill="#A6D65A" fillOpacity={0.35} />
                      </AreaChart>
                    ) : (
                      <BarChart data={vegCompareData} margin={{ top: 8, right: 12, left: 0, bottom: 20 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                        <XAxis dataKey="name" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                        <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                        <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                        <Bar dataKey="price_per_kg" name="Modal Price (₹/kg)" fill="#276B4E" radius={[6, 6, 0, 0]} />
                      </BarChart>
                    )}
                  </ResponsiveContainer>
                </div>
              )}
            </section>
          </div>
        </>
      )}
    </div>
  );
}
