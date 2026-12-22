import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Cloud,
  CloudLightning,
  CloudRain,
  CloudSun,
  Droplets,
  Info,
  MapPin,
  RefreshCw,
  Search,
  Sun,
  Thermometer,
  Umbrella,
  Wind,
} from "lucide-react";
import {
  Area,
  AreaChart,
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
import {
  fetchWeather,
  formatClock,
  searchWeatherLocations,
  updateFarmWeatherLocation,
} from "../services/api";
import type {
  FarmSettings,
  GeocodingLocationResult,
  WeatherForecast,
  WeatherIconKey,
} from "../types/growGuardian";

interface WeatherViewProps {
  weather: WeatherForecast | null;
  farm: FarmSettings;
  onUpdateWeather: (w: WeatherForecast) => void;
  onLocationUpdated?: () => void;
}

function WeatherConditionIcon({
  iconKey,
  className = "h-5 w-5",
}: {
  iconKey?: WeatherIconKey | string;
  className?: string;
}) {
  switch (iconKey) {
    case "sunny":
      return <Sun className={`${className} text-amber-500`} />;
    case "partly_cloudy":
      return <CloudSun className={`${className} text-amber-500`} />;
    case "cloudy":
      return <Cloud className={`${className} text-slate-500`} />;
    case "rainy":
      return <CloudRain className={`${className} text-blue-600`} />;
    case "thunderstorm":
      return <CloudLightning className={`${className} text-indigo-600`} />;
    case "windy":
      return <Wind className={`${className} text-[#276B4E]`} />;
    default:
      return <CloudSun className={`${className} text-[#276B4E]`} />;
  }
}

export default function WeatherView({
  weather,
  farm,
  onUpdateWeather,
  onLocationUpdated,
}: WeatherViewProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<GeocodingLocationResult[]>([]);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searching, setSearching] = useState(false);
  const [loadingWeather, setLoadingWeather] = useState(false);
  const [tempViewMode, setTempViewMode] = useState<"hourly" | "daily">("hourly");

  // Auto-refresh live Open-Meteo weather every 5 minutes cleanly while Weather tab is active
  useEffect(() => {
    const timer = window.setInterval(async () => {
      try {
        const fresh = await fetchWeather(undefined, true, false);
        onUpdateWeather(fresh);
      } catch {
        // Keep previous visible payload
      }
    }, 300000);
    return () => window.clearInterval(timer);
  }, [onUpdateWeather]);

  const handleRefreshLive = async () => {
    setLoadingWeather(true);
    try {
      const data = await fetchWeather(undefined, true, true);
      onUpdateWeather(data);
    } finally {
      setLoadingWeather(false);
    }
  };

  const handleGeocodeSearch = async (queryOverride?: string) => {
    const q = (queryOverride ?? searchQuery).trim();
    if (q.length < 2) {
      setSearchError("Enter at least 2 characters to search Indian cities or districts.");
      setSearchResults([]);
      return;
    }
    setSearching(true);
    setSearchError(null);
    try {
      const res = await searchWeatherLocations(q);
      if (res.error) {
        setSearchError(res.error);
        setSearchResults([]);
      } else if (res.results.length === 0) {
        setSearchError(`No coordinates found for "${q}". Try nearby city/district name.`);
        setSearchResults([]);
      } else {
        setSearchResults(res.results);
      }
    } catch {
      setSearchError("Geocoding service unavailable. Check internet connection.");
      setSearchResults([]);
    } finally {
      setSearching(false);
    }
  };

  const handleSelectLocation = async (item: GeocodingLocationResult) => {
    setLoadingWeather(true);
    setSearchResults([]);
    setSearchError(null);
    setSearchQuery(item.display_name);
    try {
      const res = await updateFarmWeatherLocation({
        location: item.display_name,
        latitude: item.latitude,
        longitude: item.longitude,
        district: item.name,
        state: item.admin1 || "Karnataka",
      });
      onUpdateWeather(res.weather);
      if (onLocationUpdated) onLocationUpdated();
    } finally {
      setLoadingWeather(false);
    }
  };

  const cur = weather?.current || null;
  const fc24 = weather?.forecast_24h || null;
  const hourly = weather?.hourly || fc24?.hourly || [];
  const daily = weather?.daily || [];
  const alerts = weather?.alerts || [];
  const isAvailable = Boolean(weather?.available && cur);

  return (
    <div className="space-y-5">
      {/* Header + Free Open-Meteo Geocoding Search */}
      <section className="gg-card p-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#EAF3EC] text-[#276B4E]">
              <WeatherConditionIcon iconKey={cur?.icon} className="h-6 w-6" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-extrabold text-[#17251D]">
                  Open-Meteo Farm Weather Intelligence
                </h2>
                <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
                  {weather?.source === "open_meteo"
                    ? "Open-Meteo Free API (Keyless)"
                    : weather?.source === "simulator_override"
                      ? "Field Simulator Scenario"
                      : "Weather Unavailable"}
                </span>
              </div>
              <p className="mt-0.5 flex flex-wrap items-center gap-2 text-xs text-[#77857B]">
                <span className="inline-flex items-center gap-1 font-semibold text-[#17251D]">
                  <MapPin className="h-3.5 w-3.5 text-[#276B4E]" />
                  {weather?.location || farm.location || "Mandya, Karnataka, India"}
                </span>
                <span>
                  (Lat: {(weather?.latitude ?? farm.latitude ?? 12.52).toFixed(2)}°N, Lon:{" "}
                  {(weather?.longitude ?? farm.longitude ?? 76.9).toFixed(2)}°E)
                </span>
                <span>
                  &bull; Last updated: {weather?.fetched_at ? formatClock(weather.fetched_at) : "--:--"}
                </span>
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={loadingWeather}
            onClick={handleRefreshLive}
            className="gg-btn-primary inline-flex items-center gap-1.5 px-4 py-2 text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loadingWeather ? "animate-spin" : ""}`} />
            Refresh Open-Meteo
          </button>
        </div>

        {/* Dynamic Free Geocoding Location Selector */}
        <div className="mt-4 border-t border-[#E9E8DC] pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative flex flex-1 items-center min-w-[230px]">
              <Search className="pointer-events-none absolute left-3 h-4 w-4 text-[#77857B]" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleGeocodeSearch();
                }}
                placeholder="Search any farm city/village (e.g., Mandya, Mysuru, Bengaluru, Hassan, Tumakuru)..."
                className="w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] py-2 pl-9 pr-3 text-xs font-medium text-[#17251D]"
              />
            </div>
            <button
              type="button"
              disabled={searching}
              onClick={() => handleGeocodeSearch()}
              className="gg-btn-secondary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
            >
              <Search className="h-3.5 w-3.5" />
              {searching ? "Searching..." : "Search Location"}
            </button>
          </div>

          {/* Quick Suggested Queries (trigger real Open-Meteo geocoding lookup) */}
          <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-xs">
            <span className="font-semibold text-[#77857B]">Lookup Districts:</span>
            {["Mandya", "Mysuru", "Bengaluru", "Hassan", "Tumakuru", "Belagavi", "Kolar"].map((city) => (
              <button
                key={city}
                type="button"
                onClick={() => {
                  setSearchQuery(city);
                  handleGeocodeSearch(city);
                }}
                className="rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1 text-[11px] font-semibold text-[#17251D] hover:bg-[#EAF3EC]"
              >
                {city}
              </button>
            ))}
          </div>

          {searchError && (
            <p className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-xs text-amber-800">
              {searchError}
            </p>
          )}

          {searchResults.length > 0 && (
            <div className="mt-3 grid grid-cols-1 gap-2 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3 sm:grid-cols-2 lg:grid-cols-3">
              {searchResults.map((loc, idx) => (
                <button
                  key={`${loc.latitude}-${loc.longitude}-${idx}`}
                  type="button"
                  onClick={() => handleSelectLocation(loc)}
                  className="flex items-center justify-between rounded-lg border border-[#E9E8DC] bg-white px-3 py-2 text-left text-xs transition-colors hover:border-[#276B4E] hover:bg-[#EAF3EC]"
                >
                  <div>
                    <p className="font-bold text-[#17251D]">{loc.name}</p>
                    <p className="text-[11px] text-[#77857B]">
                      {loc.admin1 ? `${loc.admin1}, ` : ""}
                      {loc.country}
                    </p>
                  </div>
                  <span className="font-mono text-[10px] font-semibold text-[#276B4E]">
                    {loc.latitude.toFixed(2)}, {loc.longitude.toFixed(2)}
                  </span>
                </button>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* Unavailable Error Banner (Zero Fake Fallback Rule) */}
      {!isAvailable && (
        <section className="rounded-2xl border border-red-200 bg-red-50 p-5 text-xs text-red-900">
          <div className="flex items-center gap-2 font-bold">
            <AlertTriangle className="h-4 w-4 text-[#EF4444]" />
            Live Open-Meteo Forecast Unavailable
          </div>
          <p className="mt-1">
            {weather?.error ||
              "Could not reach api.open-meteo.com cleanly. No placeholder weather values are fabricated. Verify network access and click Refresh Open-Meteo."}
          </p>
        </section>
      )}

      {/* Active Weather Alerts */}
      {alerts.length > 0 && (
        <section className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {alerts.map((al, i) => (
            <div
              key={`${al.title}-${i}`}
              className={`flex items-start gap-2.5 rounded-xl border p-3.5 text-xs ${
                al.severity === "critical"
                  ? "border-red-200 bg-red-50 text-red-900"
                  : al.severity === "warning"
                    ? "border-amber-200 bg-amber-50 text-amber-900"
                    : "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
              }`}
            >
              <AlertTriangle
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  al.severity === "critical"
                    ? "text-[#EF4444]"
                    : al.severity === "warning"
                      ? "text-[#F59E0B]"
                      : "text-[#276B4E]"
                }`}
              />
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-bold uppercase tracking-wide text-[10px]">
                    [{al.severity}]
                  </span>
                  <span className="font-extrabold">{al.title}</span>
                </div>
                <p className="mt-0.5 leading-relaxed">{al.message}</p>
              </div>
            </div>
          ))}
        </section>
      )}

      {/* 8 Current Observation Cards (Section 3 Exact Checklist) */}
      {isAvailable && cur && (
        <section>
          <div className="mb-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold uppercase tracking-wider text-[#77857B]">
              Actual Current Weather Observation &amp; Today&apos;s Extremes ({cur.condition})
            </span>
            <span className="gg-badge bg-[#EAF3EC] text-[#0B3022]">
              Live Observation &bull; Updated {formatClock(weather?.fetched_at)}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-4">
            {/* 1. Current Temperature */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Current Temp</span>
                <Thermometer className="h-4 w-4 text-[#F59E0B]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {cur.temp_c.toFixed(1)} °C
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">{cur.condition}</p>
            </article>

            {/* 2. Relative Humidity */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Relative Humidity</span>
                <Droplets className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {cur.humidity_percent}%
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">RH % Atmospheric</p>
            </article>

            {/* 3. Rainfall */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Rainfall (Now / 24h)</span>
                <CloudRain className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {(cur.rainfall_mm ?? cur.rain_mm_now ?? 0).toFixed(1)} mm
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">
                24h Forecast Total: {fc24?.expected_rain_mm ?? 0} mm
              </p>
            </article>

            {/* 4. Rain Probability */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Rain Probability</span>
                <Umbrella className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {cur.rain_probability_percent ?? fc24?.rain_probability_percent ?? 0}%
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">
                24h Peak Risk: {fc24?.rain_probability_percent ?? 0}%
              </p>
            </article>

            {/* 5. Wind Speed */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Wind Speed</span>
                <Wind className="h-4 w-4 text-[#276B4E]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {(cur.wind_speed_kmh ?? 0).toFixed(1)} km/h
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">10m Surface Gusts</p>
            </article>

            {/* 6. Maximum Temperature */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Maximum Temp</span>
                <Thermometer className="h-4 w-4 text-[#EF4444]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {(cur.max_temp_c ?? fc24?.max_temp_c ?? cur.temp_c).toFixed(1)} °C
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">Today&apos;s Forecast High</p>
            </article>

            {/* 7. Minimum Temperature */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>Minimum Temp</span>
                <Thermometer className="h-4 w-4 text-[#2563EB]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {(cur.min_temp_c ?? fc24?.min_temp_c ?? cur.temp_c).toFixed(1)} °C
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">Today&apos;s Forecast Low</p>
            </article>

            {/* 8. UV Index */}
            <article className="gg-card p-4">
              <div className="flex items-center justify-between text-xs font-semibold text-[#77857B]">
                <span>UV Index</span>
                <Sun className="h-4 w-4 text-[#F59E0B]" />
              </div>
              <p className="mt-2 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
                {(cur.uv_index ?? 0).toFixed(1)}
              </p>
              <p className="mt-1 text-[11px] text-[#77857B]">
                Exposure: {cur.uv_category || "Moderate"}
              </p>
            </article>
          </div>
        </section>
      )}

      {/* 4 Required Recharts Interactive Forecast Charts (Section 4) */}
      {isAvailable && hourly.length > 0 && (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-bold uppercase tracking-wider text-[#77857B]">
              Forecast Charts (Open-Meteo Numerical Weather Projections)
            </span>
            <span className="gg-badge bg-blue-50 text-[#2563EB]">
              Forecast Data &bull; Next 24 Hours &amp; 7 Days
            </span>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
            {/* 1. Temperature Trend Chart (Hourly / 7-Day Switch) */}
            <article className="gg-card p-5">
              <div className="mb-3 flex items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-[#17251D]">Temperature Trend Chart (°C)</h3>
                  <p className="text-[11px] text-[#77857B]">
                    {tempViewMode === "hourly"
                      ? "Next 24h hourly curve"
                      : "7-day Max & Min temperature forecast"}
                  </p>
                </div>
                <div className="flex rounded-lg border border-[#E9E8DC] bg-[#F7F8F5] p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setTempViewMode("hourly")}
                    className={`rounded px-2 py-0.5 font-semibold ${
                      tempViewMode === "hourly" ? "bg-[#0B3022] text-white" : "text-[#77857B]"
                    }`}
                  >
                    24h Hourly
                  </button>
                  <button
                    type="button"
                    onClick={() => setTempViewMode("daily")}
                    className={`rounded px-2 py-0.5 font-semibold ${
                      tempViewMode === "daily" ? "bg-[#0B3022] text-white" : "text-[#77857B]"
                    }`}
                  >
                    7-Day High/Low
                  </button>
                </div>
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  {tempViewMode === "hourly" ? (
                    <AreaChart data={hourly} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                      <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ borderRadius: "10px", fontSize: "12px" }} />
                      <Area
                        type="monotone"
                        dataKey="temp_c"
                        name="Temp (°C)"
                        stroke="#F59E0B"
                        fill="#F59E0B"
                        fillOpacity={0.2}
                        strokeWidth={2}
                      />
                    </AreaChart>
                  ) : (
                    <LineChart data={daily} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                      <XAxis dataKey="day_name" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                      <YAxis tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                      <Tooltip contentStyle={{ borderRadius: "10px", fontSize: "12px" }} />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <Line type="monotone" dataKey="temp_max_c" name="Max (°C)" stroke="#EF4444" strokeWidth={2.2} />
                      <Line type="monotone" dataKey="temp_min_c" name="Min (°C)" stroke="#2563EB" strokeWidth={2.2} />
                    </LineChart>
                  )}
                </ResponsiveContainer>
              </div>
            </article>

            {/* 2. Rainfall Chart */}
            <article className="gg-card p-5">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-[#17251D]">Rainfall Forecast Chart (mm)</h3>
                <p className="text-[11px] text-[#77857B]">
                  Hourly expected precipitation volume in millimeters
                </p>
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={hourly} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: "10px", fontSize: "12px" }} />
                    <Bar dataKey="rain_mm" name="Rainfall (mm)" fill="#2563EB" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </article>

            {/* 3. Relative Humidity Chart */}
            <article className="gg-card p-5">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-[#17251D]">Relative Humidity Chart (% RH)</h3>
                <p className="text-[11px] text-[#77857B]">
                  24h atmospheric moisture curve influencing evapotranspiration
                </p>
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={hourly} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: "10px", fontSize: "12px" }} />
                    <Area
                      type="monotone"
                      dataKey="humidity"
                      name="Humidity (%)"
                      stroke="#276B4E"
                      fill="#A6D65A"
                      fillOpacity={0.28}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </article>

            {/* 4. Rain Probability Chart */}
            <article className="gg-card p-5">
              <div className="mb-3">
                <h3 className="text-sm font-bold text-[#17251D]">Rain Probability Chart (%)</h3>
                <p className="text-[11px] text-[#77857B]">
                  Hourly chance of rain (%) used by Smart Irrigation Rain-Delay gate
                </p>
              </div>
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={hourly} margin={{ top: 6, right: 8, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                    <XAxis dataKey="time" tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10, fill: "#77857B" }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ borderRadius: "10px", fontSize: "12px" }} />
                    <Area
                      type="monotone"
                      dataKey="rain_prob"
                      name="Rain Probability (%)"
                      stroke="#0284c7"
                      fill="#0284c7"
                      fillOpacity={0.18}
                      strokeWidth={2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </article>
          </div>
        </section>
      )}

      {/* Hourly Strip with Wind Speed */}
      {isAvailable && hourly.length > 0 && (
        <section className="gg-card p-5">
          <h3 className="mb-3 text-sm font-bold text-[#17251D]">
            Next 24-Hour Outlook (Temperature, Rain &amp; Wind Speed)
          </h3>
          <div className="flex gap-2.5 overflow-x-auto pb-2">
            {hourly.map((h) => (
              <div
                key={h.time + (h.iso_time || "")}
                className="flex min-w-[96px] shrink-0 flex-col items-center rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2.5 text-center text-xs"
              >
                <span className="font-mono font-bold text-[#77857B]">{h.time}</span>
                <div className="my-1.5">
                  <WeatherConditionIcon iconKey={h.icon} className="h-5 w-5" />
                </div>
                <strong className="font-mono text-sm text-[#17251D]">{h.temp_c}°C</strong>
                <span className="text-[10px] text-blue-600">{h.rain_prob}% rain</span>
                <span className="text-[10px] text-[#77857B]">{h.wind_kmh} km/h</span>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* 7-Day Weather Forecast Table / Grid */}
      {isAvailable && daily.length > 0 && (
        <section className="gg-card p-5">
          <h3 className="mb-3 text-base font-bold text-[#17251D]">
            7-Day Weather Forecast ({weather?.location})
          </h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-7">
            {daily.map((d) => (
              <article
                key={d.date}
                className="flex flex-col justify-between rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3.5 text-xs"
              >
                <div>
                  <div className="flex items-center justify-between">
                    <strong className="text-sm text-[#0B3022]">{d.day_name}</strong>
                    <WeatherConditionIcon iconKey={d.icon} className="h-5 w-5" />
                  </div>
                  <p className="text-[10px] text-[#77857B]">{d.date}</p>
                  <p className="mt-1 font-semibold text-[#17251D]">{d.condition}</p>
                </div>
                <div className="mt-3 space-y-1 border-t border-[#E9E8DC] pt-2 font-mono text-[11px]">
                  <div className="flex justify-between">
                    <span className="text-[#77857B]">Max / Min</span>
                    <strong className="text-[#17251D]">
                      {d.temp_max_c}° / {d.temp_min_c}°
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#77857B]">Rain Prob</span>
                    <span className="text-blue-600">{d.rain_probability_max_pct}%</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#77857B]">Rainfall</span>
                    <span>{d.precipitation_mm} mm</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#77857B]">Wind Max</span>
                    <span>{d.wind_speed_max_kmh} km/h</span>
                  </div>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {/* Attribution Footer */}
      <footer className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#E9E8DC] bg-white px-4 py-2.5 text-[11px] text-[#77857B]">
        <span className="inline-flex items-center gap-1.5">
          <Info className="h-3.5 w-3.5 text-[#276B4E]" />
          {weather?.measurement_note ||
            "Forecast projections from Open-Meteo numerical weather models; soil & tank values come from live farm ESP32 telemetry."}
        </span>
        <a
          href={weather?.attribution_url || "https://open-meteo.com/"}
          target="_blank"
          rel="noreferrer"
          className="font-semibold text-[#276B4E] hover:underline"
        >
          {weather?.attribution || "Weather data by Open-Meteo.com (CC BY 4.0)"}
        </a>
      </footer>
    </div>
  );
}
