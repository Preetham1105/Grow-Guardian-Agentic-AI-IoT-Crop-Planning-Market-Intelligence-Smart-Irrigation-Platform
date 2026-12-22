import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Calendar,
  MapPin,
  Minus,
  RefreshCw,
  Search,
  Store,
} from "lucide-react";
import {
  fetchMandiCommodities,
  fetchMandiPrices,
  fetchRegionalDistribution,
  fetchVegetableCards,
} from "../services/api";
import type {
  MandiCommoditySummary,
  MandiPriceRecord,
  RegionalDistributionResponse,
  VegetableCardData,
} from "../types/growGuardian";

const STATES_LIST = [
  "Karnataka",
  "Maharashtra",
  "Tamil Nadu",
  "Andhra Pradesh",
  "Telangana",
  "Kerala",
];

interface MarketIntelligenceViewProps {
  defaultState?: string;
  defaultDistrict?: string;
  onSelectVegetableForAnalytics?: (commodity: string) => void;
}

export default function MarketIntelligenceView({
  defaultState = "Karnataka",
  defaultDistrict = "",
  onSelectVegetableForAnalytics,
}: MarketIntelligenceViewProps) {
  const [stateFilter, setStateFilter] = useState(defaultState || "Karnataka");
  const [districtFilter, setDistrictFilter] = useState("");
  const [marketFilter, setMarketFilter] = useState("");
  const [commodityFilter, setCommodityFilter] = useState("");
  const [dateFilter, setDateFilter] = useState("");

  const [commodities, setCommodities] = useState<MandiCommoditySummary[]>([]);
  const [cards, setCards] = useState<VegetableCardData[]>([]);
  const [records, setRecords] = useState<MandiPriceRecord[]>([]);
  const [availableDistricts, setAvailableDistricts] = useState<string[]>([]);
  const [availableMarkets, setAvailableMarkets] = useState<string[]>([]);

  const [loading, setLoading] = useState(true);
  const [tableLoading, setTableLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [retrievedAt, setRetrievedAt] = useState<string>("");
  const [regionalDist, setRegionalDist] = useState<RegionalDistributionResponse | null>(null);

  const loadMarketData = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const [commRes, cardsRes, distRes] = await Promise.all([
        fetchMandiCommodities(stateFilter),
        fetchVegetableCards({
          state: stateFilter,
          district: districtFilter || undefined,
          market: marketFilter || undefined,
          date: dateFilter || undefined,
        }),
        fetchRegionalDistribution(stateFilter, districtFilter || defaultDistrict || "Mandya"),
      ]);
      setRegionalDist(distRes);

      if (commRes.status === "error") {
        setErrorMsg(commRes.error || "Unable to load commodities from Mandi API.");
      } else {
        setCommodities(commRes.commodities || []);
      }

      if (cardsRes.status === "error") {
        setErrorMsg(cardsRes.error || "Unable to load live vegetable prices.");
        setCards([]);
      } else {
        setCards(cardsRes.cards || []);
      }
      setRetrievedAt(cardsRes.retrieved_at || commRes.retrieved_at || "");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Network error reaching Mandi API.");
    } finally {
      setLoading(false);
    }
  }, [stateFilter, districtFilter, marketFilter, dateFilter, defaultDistrict]);

  const loadDetailedPrices = useCallback(async () => {
    const targetVeg = commodityFilter || cards[0]?.vegetable || "Tomato";
    if (!targetVeg) return;
    setTableLoading(true);
    try {
      const res = await fetchMandiPrices({
        commodity: targetVeg,
        state: stateFilter,
        district: districtFilter || undefined,
        market: marketFilter || undefined,
        date: dateFilter || undefined,
        limit: 100,
      });
      setRecords(res.records || []);
      if (res.districts.length > 0 && !districtFilter) {
        setAvailableDistricts(res.districts);
      }
      if (res.markets.length > 0 && !marketFilter) {
        setAvailableMarkets(res.markets);
      }
      if (res.status === "error" && res.error) {
        setErrorMsg(res.error);
      }
    } catch {
      setRecords([]);
    } finally {
      setTableLoading(false);
    }
  }, [commodityFilter, cards, stateFilter, districtFilter, marketFilter, dateFilter]);

  useEffect(() => {
    loadMarketData();
  }, [loadMarketData]);

  useEffect(() => {
    loadDetailedPrices();
  }, [loadDetailedPrices]);

  // Also ensure districts list stays populated from cards returned
  const districtChoices = useMemo(() => {
    const set = new Set<string>(availableDistricts);
    for (const c of cards) {
      for (const r of c.records || []) {
        if (r.district) set.add(r.district);
      }
    }
    return Array.from(set).sort();
  }, [availableDistricts, cards]);

  const marketChoices = useMemo(() => {
    const set = new Set<string>(availableMarkets);
    for (const c of cards) {
      for (const r of c.records || []) {
        if ((!districtFilter || r.district === districtFilter) && r.market) {
          set.add(r.market);
        }
      }
    }
    return Array.from(set).sort();
  }, [availableMarkets, cards, districtFilter]);

  return (
    <div className="space-y-5">
      {/* Header & Dynamic Filters Card */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <Store className="h-5 w-5 text-[#276B4E]" />
              <h2 className="text-lg font-extrabold tracking-tight text-[#17251D]">
                VEGETABLE MARKET INTELLIGENCE
              </h2>
            </div>
            <p className="mt-1 text-xs text-[#77857B]">
              Live APMC wholesale rates converted accurately (1 quintal = 100 kg). Showing only commodities &amp; markets returned by the API.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="gg-badge border border-[#E9E8DC] bg-[#EAF3EC] text-[#0B3022]">
              {commodities.length} Reporting Commodities in {stateFilter}
            </span>
            {retrievedAt && (
              <span className="font-mono text-[11px] text-[#77857B]">
                Retrieved: {new Date(retrievedAt).toLocaleTimeString()}
              </span>
            )}
            <button
              type="button"
              onClick={loadMarketData}
              className="gg-btn-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-xs"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh API
            </button>
          </div>
        </div>

        {/* Multi-Filter Bar */}
        <div className="mt-4 grid grid-cols-1 gap-3 border-t border-[#E9E8DC] pt-4 sm:grid-cols-2 lg:grid-cols-5">
          <label className="text-xs font-medium text-[#77857B]">
            State
            <select
              value={stateFilter}
              onChange={(e) => {
                setStateFilter(e.target.value);
                setDistrictFilter("");
                setMarketFilter("");
                setCommodityFilter("");
              }}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]"
            >
              {STATES_LIST.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-medium text-[#77857B]">
            District (API Reported)
            <select
              value={districtFilter}
              onChange={(e) => {
                setDistrictFilter(e.target.value);
                setMarketFilter("");
              }}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]"
            >
              <option value="">All Districts ({districtChoices.length})</option>
              {districtChoices.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-medium text-[#77857B]">
            APMC Market
            <select
              value={marketFilter}
              onChange={(e) => setMarketFilter(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]"
            >
              <option value="">All Markets ({marketChoices.length})</option>
              {marketChoices.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-medium text-[#77857B]">
            Vegetable / Commodity
            <select
              value={commodityFilter}
              onChange={(e) => setCommodityFilter(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]"
            >
              <option value="">All Key Vegetables</option>
              {commodities.map((c) => (
                <option key={c.commodity} value={c.commodity}>
                  {c.commodity} ({c.markets} mkts)
                </option>
              ))}
            </select>
          </label>

          <label className="text-xs font-medium text-[#77857B]">
            Reporting Date
            <div className="relative mt-1">
              <input
                type="date"
                value={dateFilter}
                onChange={(e) => setDateFilter(e.target.value)}
                className="w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-xs font-semibold text-[#17251D]"
              />
            </div>
          </label>
        </div>
      </section>

      {/* Regional Market Saturation & Oversupply Warning */}
      {regionalDist && regionalDist.saturation_alerts.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-300 bg-amber-50/90 px-4 py-3 text-xs text-amber-950">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-[#F59E0B]" />
            <div>
              <p className="font-extrabold">
                MARKET SATURATION WARNING ({regionalDist.region_label})
              </p>
              <p className="mt-0.5 text-[11px]">
                {regionalDist.saturation_alerts
                  .map((a) => `${a.crop_name} (${a.share_pct}% of registered farmers — ${a.status})`)
                  .join(" • ")}{" "}
                — Risk of wholesale price drops on harvest arrival.
              </p>
            </div>
          </div>
          <span className="gg-badge border border-amber-300 bg-white font-mono text-[10px] font-bold text-amber-900">
            {regionalDist.total_registered_farmers} Tracked Farmers
          </span>
        </div>
      )}

      {/* API Error Alert */}
      {errorMsg && (
        <div className="flex items-center gap-2.5 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs font-medium text-red-900">
          <AlertCircle className="h-4 w-4 shrink-0 text-[#EF4444]" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Vegetable Market Price Cards */}
      {loading ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((i) => (
            <div key={i} className="gg-card h-40 animate-pulse p-5">
              <div className="h-4 w-28 rounded bg-[#E9E8DC]" />
              <div className="mt-4 h-7 w-24 rounded bg-[#EAF3EC]" />
              <div className="mt-4 h-3 w-full rounded bg-[#E9E8DC]" />
            </div>
          ))}
        </div>
      ) : cards.length === 0 ? (
        <div className="gg-card p-8 text-center text-sm text-[#77857B]">
          No live vegetable prices returned by the Mandi API for these filters. Try clearing District/Date filters or refreshing.
        </div>
      ) : (
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {cards
            .filter((c) => !commodityFilter || c.vegetable === commodityFilter)
            .map((card) => {
              const isUp = card.trend === "up";
              const isDown = card.trend === "down";
              return (
                <article
                  key={card.vegetable}
                  className="gg-card gg-card-interactive flex flex-col justify-between p-5"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-extrabold text-[#17251D]">{card.vegetable}</h3>
                        <p className="text-[11px] font-medium text-[#77857B]">
                          {card.markets_count} APMC {card.markets_count === 1 ? "report" : "reports"}
                        </p>
                      </div>

                      <span
                        className={`gg-badge ${
                          isUp
                            ? "bg-[#EAF3EC] text-[#276B4E]"
                            : isDown
                              ? "bg-red-50 text-[#EF4444]"
                              : "bg-[#F7F8F5] text-[#77857B]"
                        }`}
                      >
                        {isUp ? (
                          <ArrowUpRight className="h-3.5 w-3.5 text-[#276B4E]" />
                        ) : isDown ? (
                          <ArrowDownRight className="h-3.5 w-3.5 text-[#EF4444]" />
                        ) : (
                          <Minus className="h-3.5 w-3.5" />
                        )}
                        {card.change_percent !== null
                          ? `${card.change_percent > 0 ? "+" : ""}${card.change_percent}%`
                          : "Latest"}
                      </span>
                    </div>

                    <div className="mt-3 flex items-baseline gap-2">
                      <span className="font-mono text-2xl font-extrabold text-[#0B3022] tabular-nums">
                        ₹{card.price_per_kg.toFixed(2)}
                      </span>
                      <span className="text-xs font-semibold text-[#77857B]">/ kg</span>
                    </div>
                    <p className="font-mono text-xs font-semibold text-[#276B4E] tabular-nums">
                      Modal: ₹{card.modal_price.toLocaleString()} / quintal
                    </p>
                  </div>

                  <div className="mt-3 space-y-1 border-t border-[#E9E8DC] pt-3 text-[11px] text-[#77857B]">
                    <p className="flex items-center gap-1 truncate text-[#17251D]">
                      <MapPin className="h-3 w-3 shrink-0 text-[#276B4E]" />
                      <span className="truncate font-medium">{card.market}</span>
                    </p>
                    <div className="flex items-center justify-between">
                      <span className="flex items-center gap-1">
                        <Calendar className="h-3 w-3" />
                        {card.reporting_date}
                      </span>
                      {onSelectVegetableForAnalytics && (
                        <button
                          type="button"
                          onClick={() => onSelectVegetableForAnalytics(card.vegetable)}
                          className="font-semibold text-[#276B4E] hover:underline"
                        >
                          Trends &rarr;
                        </button>
                      )}
                    </div>
                  </div>
                </article>
              );
            })}
        </section>
      )}

      {/* Detailed APMC Price Table (1 Quintal & Per Kg Breakdown) */}
      <section className="gg-card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-bold text-[#17251D]">
              Detailed APMC Market Table — {commodityFilter || cards[0]?.vegetable || "Tomato"}
            </h3>
            <p className="text-xs text-[#77857B]">
              Exact wholesale records reported by agricultural markets in {stateFilter}
            </p>
          </div>

          <div className="flex items-center gap-2 text-xs text-[#77857B]">
            <Search className="h-3.5 w-3.5" />
            <span>Showing {records.length} market rows</span>
          </div>
        </div>

        {tableLoading ? (
          <p className="py-8 text-center text-xs text-[#77857B]">Loading market breakdown...</p>
        ) : records.length === 0 ? (
          <p className="rounded-xl border border-dashed border-[#E9E8DC] bg-[#F7F8F5] py-6 text-center text-xs text-[#77857B]">
            No market rows returned for this selection.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-[#E9E8DC] text-[11px] font-semibold uppercase text-[#77857B]">
                  <th className="py-2.5 pr-4">Vegetable</th>
                  <th className="py-2.5 pr-4">District</th>
                  <th className="py-2.5 pr-4">Market</th>
                  <th className="py-2.5 pr-4">Variety</th>
                  <th className="py-2.5 pr-4">Min / Max (₹/qtl)</th>
                  <th className="py-2.5 pr-4">Modal (₹/qtl)</th>
                  <th className="py-2.5 pr-4">Price / kg</th>
                  <th className="py-2.5">Reporting Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#E9E8DC]/60">
                {records.map((r, i) => (
                  <tr key={`${r.market}-${r.variety}-${r.reporting_date}-${i}`} className="hover:bg-[#F7F8F5]">
                    <td className="py-2.5 pr-4 font-bold text-[#17251D]">{r.commodity}</td>
                    <td className="py-2.5 pr-4">{r.district}</td>
                    <td className="py-2.5 pr-4 font-medium text-[#17251D]">{r.market}</td>
                    <td className="py-2.5 pr-4 text-[#77857B]">{r.variety}</td>
                    <td className="py-2.5 pr-4 font-mono tabular-nums">
                      ₹{r.min_price?.toLocaleString() ?? "--"} – ₹{r.max_price?.toLocaleString() ?? "--"}
                    </td>
                    <td className="py-2.5 pr-4 font-mono font-bold text-[#0B3022] tabular-nums">
                      ₹{r.modal_price.toLocaleString()}
                    </td>
                    <td className="py-2.5 pr-4 font-mono font-bold text-[#276B4E] tabular-nums">
                      ₹{r.price_per_kg.toFixed(2)}/kg
                    </td>
                    <td className="py-2.5 font-mono text-[#77857B]">{r.reporting_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
