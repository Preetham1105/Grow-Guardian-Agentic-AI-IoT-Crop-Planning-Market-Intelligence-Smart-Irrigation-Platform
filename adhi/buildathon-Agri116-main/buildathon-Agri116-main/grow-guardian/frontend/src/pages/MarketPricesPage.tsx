import { useEffect, useState } from "react";
import { RefreshCw, ShoppingBasket } from "lucide-react";
import { api } from "../lib/api";
import type { MarketPricesResponse } from "../types/growGuardian";

export function MarketPricesPage() {
  const [market, setMarket] = useState("Mandya");
  const [vegetable, setVegetable] = useState("All");
  const [data, setData] = useState<MarketPricesResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async (refresh = false) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.getMarketPrices(market, vegetable === "All" ? undefined : vegetable, refresh);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load market prices.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(false);
  }, [market, vegetable]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <ShoppingBasket className="h-5 w-5 text-emerald-700" /> Vegetable Market Intelligence (Karnataka)
          </h1>
          <p className="text-xs text-slate-600">
            Agmarknet (`data.gov.in`) market rates in ₹ per Quintal (100 kg). Live vs cached snapshots are clearly tagged.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          >
            <option value="Mandya">Mandya</option>
            <option value="Binny Mill">Bengaluru (Binny Mill)</option>
            <option value="Mysuru">Mysuru (Bandipalya)</option>
            <option value="Kolar">Kolar</option>
            <option value="Hubballi">Hubballi</option>
            <option value="Belagavi">Belagavi</option>
            <option value="all">All Karnataka Markets</option>
          </select>

          <select
            value={vegetable}
            onChange={(e) => setVegetable(e.target.value)}
            className="rounded-xl border border-emerald-200 bg-white px-3 py-2 text-xs font-semibold"
          >
            <option value="All">All 12 Vegetables</option>
            {(data?.available_vegetables || [
              "Tomato", "Onion", "Potato", "Cabbage", "Cauliflower", "Carrot",
              "Beans", "Brinjal", "Chilli", "Cucumber", "Capsicum", "Ladies Finger",
            ]).map((v) => (
              <option key={v} value={v}>
                {v}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => load(true)}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Sync Agmarknet
          </button>
        </div>
      </div>

      {data && (
        <div
          className={`rounded-xl px-4 py-3 text-xs border flex flex-wrap items-center justify-between gap-2 ${
            data.is_live
              ? "bg-emerald-50 border-emerald-200 text-emerald-900"
              : "bg-amber-50 border-amber-200 text-amber-900"
          }`}
        >
          <span>
            <strong>{data.is_live ? "LIVE AGMARKNET DATA:" : "CACHED / REFERENCE DATA:"}</strong> {data.status_note}
          </span>
          <span className="font-semibold">Last Updated: {data.last_updated_date}</span>
        </div>
      )}

      {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>}

      <div className="gg-card overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-emerald-50 text-emerald-950">
            <tr>
              <th className="p-3">Vegetable</th>
              <th className="p-3">Market</th>
              <th className="p-3">Location / District</th>
              <th className="p-3">Min (₹/qtl)</th>
              <th className="p-3">Modal / Current (₹/qtl)</th>
              <th className="p-3">Max (₹/qtl)</th>
              <th className="p-3">Updated Date</th>
              <th className="p-3">Feed Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {(data?.prices || []).map((row, idx) => (
              <tr key={`${row.vegetable}-${row.market_name}-${idx}`} className="hover:bg-emerald-50/30">
                <td className="p-3 font-bold text-emerald-950">{row.vegetable}</td>
                <td className="p-3">{row.market_name}</td>
                <td className="p-3">
                  {row.district}, {row.state}
                </td>
                <td className="p-3">₹{row.min_price_quintal.toLocaleString()}</td>
                <td className="p-3 font-bold text-emerald-800">₹{row.modal_price_quintal.toLocaleString()}</td>
                <td className="p-3">₹{row.max_price_quintal.toLocaleString()}</td>
                <td className="p-3">{row.arrival_date}</td>
                <td className="p-3">
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                      row.is_live ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"
                    }`}
                  >
                    {row.is_live ? "Live" : "Reference/Cached"}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
