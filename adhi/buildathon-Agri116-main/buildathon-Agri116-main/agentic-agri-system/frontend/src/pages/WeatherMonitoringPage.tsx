import { useEffect, useState } from "react";
import { CloudRain, CloudSun, RefreshCw, Wind } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import type { Farm, WeatherData } from "../types/agri";

interface WeatherMonitoringPageProps {
  farm: Farm;
}

export function WeatherMonitoringPage({ farm }: WeatherMonitoringPageProps) {
  const [weather, setWeather] = useState<WeatherData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadWeather = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.getWeather(farm.id);
      setWeather(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load weather.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadWeather();
  }, [farm.id]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <CloudSun className="h-5 w-5 text-emerald-700" /> Weather Monitoring & Forecast
          </h1>
          <p className="text-xs text-slate-600">
            Configurable weather integration for {farm.location_name} ({farm.latitude}, {farm.longitude}).
          </p>
        </div>

        <button
          type="button"
          onClick={loadWeather}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border border-emerald-200 bg-white text-xs font-semibold cursor-pointer"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} /> Refresh Forecast
        </button>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {weather && (
        <>
          <div className="agri-card p-5 grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
            <div>
              <span
                className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full ${
                  weather.fallback_mode ? "bg-amber-100 text-amber-800" : "bg-emerald-100 text-emerald-800"
                }`}
              >
                Provider: {weather.provider}
              </span>
              <p className="text-3xl font-bold text-slate-900 mt-2">{weather.temperature_c}°C</p>
              <p className="text-sm text-slate-600">{weather.condition}</p>
            </div>

            <div className="grid grid-cols-3 gap-2 text-xs">
              <div className="rounded-xl bg-emerald-50 p-3">
                <p className="text-slate-500">Humidity</p>
                <p className="font-bold text-base text-slate-900">{weather.humidity_pct}%</p>
              </div>
              <div className="rounded-xl bg-sky-50 p-3">
                <p className="text-slate-500">Rainfall</p>
                <p className="font-bold text-base text-sky-900">{weather.rainfall_mm} mm</p>
              </div>
              <div className="rounded-xl bg-slate-50 p-3">
                <p className="text-slate-500">Wind</p>
                <p className="font-bold text-base text-slate-900 flex items-center gap-1">
                  <Wind className="h-3.5 w-3.5" /> {weather.wind_kmh}
                </p>
              </div>
            </div>

            <div className="rounded-xl bg-emerald-900 text-white p-4 text-xs">
              <p className="font-semibold text-emerald-300 flex items-center gap-1.5">
                <CloudRain className="h-4 w-4" /> Smart Irrigation Weather Advisory
              </p>
              <p className="mt-1 leading-relaxed">{weather.irrigation_advisory}</p>
            </div>
          </div>

          <div className="agri-card p-5">
            <h2 className="font-semibold text-slate-900 mb-3">5-Day Temperature & Precipitation Forecast</h2>
            <div className="h-64 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={weather.forecast}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Bar dataKey="temp_max_c" name="Max Temp (°C)" fill="#d97706" radius={[6, 6, 0, 0]} />
                  <Bar dataKey="precipitation_mm" name="Rain (mm)" fill="#0284c7" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
            {weather.forecast.map((d) => (
              <div key={d.date} className="agri-card p-4 text-xs space-y-1.5">
                <p className="font-bold text-emerald-950">{d.date}</p>
                <p className="text-slate-700 font-medium">{d.condition}</p>
                <p className="text-slate-600">
                  Temp: {d.temp_min_c}° – {d.temp_max_c}°C
                </p>
                <p className="text-sky-700 font-semibold">
                  Rain: {d.precipitation_mm} mm ({d.precipitation_probability_pct}%)
                </p>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
