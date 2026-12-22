import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bell,
  Check,
  CheckCircle2,
  CloudRain,
  Download,
  FileText,
  Gauge,
  Leaf,
  Save,
  Settings,
} from "lucide-react";
import {
  acknowledgeAlert,
  fetchOptimizationSummary,
  fetchReportsSummary,
  fetchSettings,
  formatClock,
  getReportDownloadUrl,
  updateSettings,
} from "../services/api";
import type {
  AlertItem,
  DecisionEventItem,
  ResourceOptimizationSummary,
  SdgMetrics,
  WeatherForecast,
} from "../types/growGuardian";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

/* -------------------------------------------------------------------------- */
/* 8. Resource Optimization Page                                              */
/* -------------------------------------------------------------------------- */

export function ResourceOptimizationPage({
  sdgMetrics,
  decisionEvents,
  weather,
}: {
  sdgMetrics: SdgMetrics;
  decisionEvents: DecisionEventItem[];
  weather: WeatherForecast | null;
}) {
  const [opt, setOpt] = useState<ResourceOptimizationSummary | null>(null);

  useEffect(() => {
    fetchOptimizationSummary()
      .then(setOpt)
      .catch(() => {});
  }, [sdgMetrics.completed_cycles]);

  return (
    <div className="space-y-5">
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <article className="gg-card p-5">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-[#77857B]">
            <span>Water Saved</span>
            <Gauge className="h-4 w-4 text-[#276B4E]" />
          </div>
          <p className="mt-3 font-mono text-2xl font-extrabold text-[#0B3022] tabular-nums">
            {opt?.water_usage.water_efficiency_pct ?? sdgMetrics.water_saved_percent}% (
            {(opt?.water_usage.estimated_water_saved_liters ?? sdgMetrics.water_saved_liters).toLocaleString()} L)
          </p>
          <p className="mt-1 text-xs text-[#77857B]">Avoided fixed-timer over-pumping</p>
        </article>

        <article className="gg-card p-5">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-[#77857B]">
            <span>Fertilizer Efficiency</span>
            <Leaf className="h-4 w-4 text-[#276B4E]" />
          </div>
          <p className="mt-3 font-mono text-2xl font-extrabold text-[#0B3022] tabular-nums">
            {opt?.fertilizer_usage.estimated_reduction_pct ?? sdgMetrics.fertilizer_reduction_percent}% Less NPK
          </p>
          <p className="mt-1 text-xs text-[#77857B]">
            Logged applied: {opt?.fertilizer_usage.total_applied_kg ?? 0} kg ({opt?.fertilizer_usage.logged_applications ?? 0} logs)
          </p>
        </article>

        <article className="gg-card p-5">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-[#77857B]">
            <span>Daily / Weekly / Monthly</span>
            <CloudRain className="h-4 w-4 text-[#2563EB]" />
          </div>
          <p className="mt-3 font-mono text-lg font-extrabold text-[#17251D] tabular-nums">
            {opt?.water_usage.daily_liters ?? 0}L / {opt?.water_usage.weekly_liters ?? 0}L /{" "}
            {opt?.water_usage.monthly_liters ?? 0}L
          </p>
          <p className="mt-1 text-xs text-[#77857B]">
            {opt?.water_usage.irrigation_frequency_7d ?? sdgMetrics.completed_cycles} runs (7d) &bull;{" "}
            {sdgMetrics.rain_delay_events} rain skips
          </p>
        </article>

        <article className="gg-card p-5">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-[#77857B]">
            <span>Pump Operating Hours</span>
            <CheckCircle2 className="h-4 w-4 text-[#276B4E]" />
          </div>
          <p className="mt-3 font-mono text-2xl font-extrabold text-[#17251D] tabular-nums">
            {(opt?.water_usage.pump_operating_hours ?? 0).toFixed(2)} hrs
          </p>
          <p className="mt-1 text-xs text-[#77857B]">
            {sdgMetrics.total_dispensed_liters.toLocaleString()} L total metered
          </p>
        </article>
      </section>

      {/* Daily Water Consumption Chart + AI Suggestions */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <section className="gg-card p-5">
          <h3 className="text-base font-bold text-[#17251D]">Daily Water Dispensed Trend (Liters)</h3>
          <p className="mb-3 text-xs text-[#77857B]">Aggregated from logged smart irrigation pump runs</p>
          {(opt?.daily_series?.length ?? 0) === 0 ? (
            <p className="py-10 text-center text-xs text-[#77857B]">
              No completed irrigation cycles recorded yet.
            </p>
          ) : (
            <div className="h-52 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={opt?.daily_series || []} margin={{ top: 6, right: 10, left: -12, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E9E8DC" vertical={false} />
                  <XAxis dataKey="date" tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                  <YAxis tick={{ fontSize: 11, fill: "#77857B" }} axisLine={false} tickLine={false} />
                  <Tooltip contentStyle={{ borderRadius: "12px", borderColor: "#E9E8DC", fontSize: "12px" }} />
                  <Bar dataKey="liters" name="Liters" fill="#276B4E" radius={[6, 6, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </section>

        <section className="gg-card p-5">
          <h3 className="text-base font-bold text-[#17251D]">
            AI Waste-Reduction &amp; Resource Suggestions
          </h3>
          <p className="mb-3 text-xs text-[#77857B]">
            Actionable water and fertilizer recommendations computed from farm telemetry &amp; rain outlook
          </p>
          <ul className="space-y-2.5 text-xs">
            {(opt?.ai_suggestions || []).map((s, idx) => (
              <li
                key={idx}
                className="flex items-start gap-2 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-3 text-[#17251D]"
              >
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#276B4E]" />
                <span>{s}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {weather && weather.available && weather.current && weather.forecast_24h && (
        <section className="gg-card p-5">
          <h3 className="text-sm font-bold text-[#17251D]">
            24h Weather Impact on Resource Planning ({weather.location})
          </h3>
          <p className="mt-1 text-xs text-[#77857B]">
            Current: {weather.current.temp_c}°C, {weather.current.humidity_percent}% RH ({weather.current.condition}) &bull;
            24h Rain Probability: <strong>{weather.forecast_24h.rain_probability_percent}%</strong> (
            {weather.forecast_24h.expected_rain_mm} mm) — {weather.forecast_24h.summary}
          </p>
        </section>
      )}

      <section className="gg-card p-5">
        <h3 className="text-base font-bold text-[#17251D]">Autonomous Optimization Decision Log</h3>
        <p className="mb-3 text-xs text-[#77857B]">
          Event-driven state transitions only (Pump ON, Completed, Rain Delay, Manual Override)
        </p>

        {decisionEvents.length === 0 ? (
          <p className="py-6 text-center text-xs text-[#77857B]">No transitions recorded yet.</p>
        ) : (
          <div className="divide-y divide-[#E9E8DC]">
            {decisionEvents.map((ev) => (
              <div key={ev.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs">
                <div className="flex items-center gap-2.5">
                  <span
                    className={`h-2.5 w-2.5 rounded-full ${
                      ev.event_type === "pump_triggered"
                        ? "bg-[#2563EB]"
                        : ev.event_type === "rain_delay"
                          ? "bg-[#F59E0B]"
                          : "bg-[#276B4E]"
                    }`}
                  />
                  <span className="font-bold text-[#17251D]">{ev.title}</span>
                  <span className="text-[#77857B]">{ev.reason}</span>
                </div>
                <span className="font-mono text-[#77857B]">{formatClock(ev.created_at)}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* 9. Alerts Page                                                             */
/* -------------------------------------------------------------------------- */

export function AlertsPage({
  alerts,
  onRefreshAlerts,
}: {
  alerts: AlertItem[];
  onRefreshAlerts: () => void;
}) {
  const [filter, setFilter] = useState<"all" | "unread" | "critical" | "saturation">("all");

  const visible = alerts.filter((a) => {
    if (filter === "unread") return !a.acknowledged;
    if (filter === "critical") return a.severity === "critical";
    if (filter === "saturation") return a.category.toUpperCase().includes("SATURATION");
    return true;
  });

  const handleAck = async (id: number) => {
    await acknowledgeAlert(id);
    onRefreshAlerts();
  };

  return (
    <section className="gg-card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Bell className="h-5 w-5 text-[#276B4E]" />
          <h2 className="text-base font-extrabold text-[#17251D]">System &amp; Agronomic Alerts</h2>
        </div>

        <div className="inline-flex flex-wrap rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-1">
          {([
            { id: "all", label: "All" },
            { id: "unread", label: "Unread" },
            { id: "critical", label: "Critical" },
            { id: "saturation", label: "Market Saturation" },
          ] as const).map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setFilter(f.id)}
              className={`rounded-lg px-3 py-1 text-xs font-semibold ${
                filter === f.id ? "bg-[#276B4E] text-white" : "text-[#77857B] hover:text-[#17251D]"
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {visible.length === 0 ? (
        <p className="rounded-xl border border-dashed border-[#E9E8DC] bg-[#F7F8F5] py-10 text-center text-xs text-[#77857B]">
          No alerts matching this filter.
        </p>
      ) : (
        <div className="space-y-3">
          {visible.map((al) => (
            <div
              key={al.id}
              className={`flex flex-wrap items-center justify-between gap-3 rounded-xl border p-4 text-xs ${
                al.severity === "critical"
                  ? "border-red-200 bg-red-50/70"
                  : al.severity === "warning"
                    ? "border-amber-200 bg-amber-50/70"
                    : "border-[#E9E8DC] bg-[#F7F8F5]"
              }`}
            >
              <div className="flex items-start gap-3">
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
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="font-bold text-[#17251D]">{al.title}</p>
                    <span
                      className={`rounded-full px-2 py-0.5 font-mono text-[10px] font-bold uppercase ${
                        al.category.toUpperCase().includes("SATURATION")
                          ? "bg-amber-100 text-amber-900 border border-amber-300"
                          : "bg-white/70 text-[#77857B] border border-[#E9E8DC]"
                      }`}
                    >
                      {al.category}
                    </span>
                    <span className="font-mono text-[10px] text-[#77857B]">
                      {formatClock(al.created_at)}
                    </span>
                  </div>
                  <p className="mt-0.5 text-[#77857B]">{al.message}</p>
                </div>
              </div>

              {al.acknowledged ? (
                <span className="gg-badge bg-[#EAF3EC] text-[#276B4E]">Acknowledged</span>
              ) : (
                <button
                  type="button"
                  onClick={() => handleAck(al.id)}
                  className="gg-btn-secondary inline-flex items-center gap-1 px-3 py-1.5 text-xs"
                >
                  <Check className="h-3.5 w-3.5" />
                  Acknowledge
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

/* -------------------------------------------------------------------------- */
/* 10. Reports Page                                                           */
/* -------------------------------------------------------------------------- */

export function ReportsPage() {
  const [report, setReport] = useState<Record<string, unknown> | null>(null);
  const [reportType, setReportType] = useState<"sensor" | "irrigation" | "water" | "market" | "crop">(
    "sensor"
  );
  const [loading, setLoading] = useState(true);

  const loadReport = useCallback(async () => {
    setLoading(true);
    try {
      const data = await fetchReportsSummary();
      setReport(data);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const downloadJson = () => {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `grow-guardian-report-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <section className="gg-card space-y-4 p-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E9E8DC] pb-4">
        <div className="flex items-center gap-2">
          <FileText className="h-5 w-5 text-[#276B4E]" />
          <div>
            <h2 className="text-base font-extrabold text-[#17251D]">
              Farm Agronomy &amp; Audit Reports (CSV &amp; PDF Export)
            </h2>
            <p className="text-xs text-[#77857B]">
              Download authentic sensor, irrigation, water optimization, Mandi price, and crop lifecycle reports
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <a
            href={getReportDownloadUrl(reportType, "csv")}
            download
            className="gg-btn-secondary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
          >
            <Download className="h-3.5 w-3.5" />
            Download CSV ({reportType})
          </a>
          <a
            href={getReportDownloadUrl(reportType, "pdf")}
            download
            className="gg-btn-primary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
          >
            <Download className="h-3.5 w-3.5" />
            Download PDF ({reportType})
          </a>
          <button
            type="button"
            disabled={!report}
            onClick={downloadJson}
            className="gg-btn-secondary inline-flex items-center gap-1.5 px-3.5 py-2 text-xs"
          >
            <Download className="h-3.5 w-3.5" />
            JSON Snapshot
          </button>
        </div>
      </div>

      {/* 5 Report Categories */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "sensor" as const, label: "Sensor Reports" },
          { id: "irrigation" as const, label: "Irrigation Logs" },
          { id: "water" as const, label: "Water Consumption" },
          { id: "market" as const, label: "Market Price Analysis" },
          { id: "crop" as const, label: "Crop Growth & Advisory" },
        ].map((cat) => (
          <button
            key={cat.id}
            type="button"
            onClick={() => setReportType(cat.id)}
            className={`rounded-xl border px-3.5 py-1.5 text-xs font-semibold transition-colors ${
              reportType === cat.id
                ? "border-[#276B4E] bg-[#0B3022] text-white"
                : "border-[#E9E8DC] bg-[#F7F8F5] text-[#77857B] hover:text-[#17251D]"
            }`}
          >
            {cat.label}
          </button>
        ))}
      </div>

      {loading || !report ? (
        <p className="py-10 text-center text-xs text-[#77857B]">Compiling farm report...</p>
      ) : (
        <pre className="max-h-[480px] overflow-auto rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] p-4 font-mono text-xs text-[#17251D]">
          {JSON.stringify(report, null, 2)}
        </pre>
      )}
    </section>
  );
}

/* -------------------------------------------------------------------------- */
/* 11. Settings Page                                                          */
/* -------------------------------------------------------------------------- */

export function SettingsPage({
  onSaved,
  darkMode = false,
  onToggleDarkMode,
}: {
  onSaved: () => void;
  darkMode?: boolean;
  onToggleDarkMode?: () => void;
}) {
  const [form, setForm] = useState<Record<string, unknown>>({});
  const [firebaseUrl, setFirebaseUrl] = useState("");
  const [ollamaUrl, setOllamaUrl] = useState("http://127.0.0.1:11434");
  const [ollamaModel, setOllamaModel] = useState("llama3.2");
  const [savedBanner, setSavedBanner] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchSettings()
      .then((res) => {
        setForm(res.farm || {});
        setFirebaseUrl(String((res.firebase as Record<string, unknown>)?.firebase_db_url || ""));
        setOllamaUrl(res.ollama?.base_url || "http://127.0.0.1:11434");
        setOllamaModel(res.ollama?.model || "llama3.2");
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedBanner("");
    await updateSettings({
      ...form,
      firebase_db_url: firebaseUrl,
      ollama_base_url: ollamaUrl,
      ollama_model: ollamaModel,
    });
    setSavedBanner("Farm profile, irrigation safety limits, and integration settings saved.");
    onSaved();
  };

  if (loading) {
    return <div className="gg-card p-8 text-center text-xs text-[#77857B]">Loading settings...</div>;
  }

  return (
    <form onSubmit={handleSave} className="gg-card space-y-5 p-6">
      <div className="flex items-center gap-2 border-b border-[#E9E8DC] pb-4">
        <Settings className="h-5 w-5 text-[#276B4E]" />
        <div>
          <h2 className="text-base font-extrabold text-[#17251D]">
            Farm, IoT Safety, Firebase &amp; Ollama Configuration
          </h2>
          <p className="text-xs text-[#77857B]">
            Updates take effect immediately across the backend and hardware interlocks
          </p>
        </div>
      </div>

      {savedBanner && (
        <div className="rounded-xl border border-[#cce2cf] bg-[#EAF3EC] px-4 py-2.5 text-xs font-semibold text-[#0B3022]">
          {savedBanner}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <label className="text-xs font-medium text-[#77857B]">
          Farm Name
          <input
            type="text"
            value={String(form.farm_name || "")}
            onChange={(e) => setForm({ ...form, farm_name: e.target.value })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Farmer Name
          <input
            type="text"
            value={String(form.farmer_name || "")}
            onChange={(e) => setForm({ ...form, farmer_name: e.target.value })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          District (Karnataka Market Focus)
          <input
            type="text"
            value={String(form.district || "")}
            onChange={(e) => setForm({ ...form, district: e.target.value })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Moisture Trigger (%)
          <input
            type="number"
            value={Number(form.moisture_trigger_pct || 42)}
            onChange={(e) => setForm({ ...form, moisture_trigger_pct: Number(e.target.value) })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Max Pump Safety Limit (sec)
          <input
            type="number"
            min={60}
            max={1800}
            value={Number(form.max_runtime_safety_sec || 900)}
            onChange={(e) => setForm({ ...form, max_runtime_safety_sec: Number(e.target.value) })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Water Tank Capacity (Liters)
          <input
            type="number"
            value={Number(form.tank_capacity_liters || 5000)}
            onChange={(e) => setForm({ ...form, tank_capacity_liters: Number(e.target.value) })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B] sm:col-span-2">
          Firebase Realtime Database URL (Optional REST Sync)
          <input
            type="url"
            placeholder="https://your-project-default-rtdb.firebaseio.com"
            value={firebaseUrl}
            onChange={(e) => setFirebaseUrl(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-xs text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Ollama Model Name
          <input
            type="text"
            value={ollamaModel}
            onChange={(e) => setOllamaModel(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-xs text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Ollama Base URL
          <input
            type="text"
            value={ollamaUrl}
            onChange={(e) => setOllamaUrl(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-xs text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Sensor Polling Interval (sec)
          <input
            type="number"
            min={2}
            max={300}
            value={Number(form.sensor_interval_sec || 5)}
            onChange={(e) => setForm({ ...form, sensor_interval_sec: Number(e.target.value) })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 font-mono text-sm text-[#17251D]"
          />
        </label>

        <label className="text-xs font-medium text-[#77857B]">
          Preferred Primary Crop
          <input
            type="text"
            value={String(form.selected_crop || "Tomato")}
            onChange={(e) => setForm({ ...form, selected_crop: e.target.value })}
            className="mt-1 w-full rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3 py-2 text-sm text-[#17251D]"
          />
        </label>

        <div className="flex items-center justify-between rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3.5 py-2.5 text-xs font-semibold text-[#17251D]">
          <span>Theme Preference</span>
          {onToggleDarkMode && (
            <button
              type="button"
              onClick={onToggleDarkMode}
              className="gg-btn-secondary px-3 py-1.5 text-xs"
            >
              {darkMode ? "Switch to Light Mode" : "Switch to Dark Mode"}
            </button>
          )}
        </div>

        <label className="flex items-center gap-2.5 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3.5 py-2.5 text-xs font-semibold text-[#17251D] sm:col-span-2">
          <input
            type="checkbox"
            checked={Boolean(form.simulation_mode)}
            onChange={(e) => setForm({ ...form, simulation_mode: e.target.checked })}
            className="h-4 w-4 accent-[#276B4E]"
          />
          Enable Clear Simulation Mode Label (use synthetic ESP32 telemetry when hardware is offline)
        </label>

        <label className="flex items-center gap-2.5 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-3.5 py-2.5 text-xs font-semibold text-[#17251D] sm:col-span-2">
          <input
            type="checkbox"
            checked={Boolean(form.hardware_authorized)}
            onChange={(e) => setForm({ ...form, hardware_authorized: e.target.checked })}
            className="h-4 w-4 accent-[#276B4E]"
          />
          Authorize Physical ESP32 Relay Hardware (uncheck to require approval before live relay commands)
        </label>
      </div>

      <div className="flex justify-end border-t border-[#E9E8DC] pt-4">
        <button type="submit" className="gg-btn-primary inline-flex items-center gap-2 px-5 py-2.5 text-sm">
          <Save className="h-4 w-4" />
          Save Settings
        </button>
      </div>
    </form>
  );
}
