import { useEffect, useState } from "react";
import { AlertTriangle, Bell, CheckCircle2, RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import type { AlertItem, Farm } from "../types/agri";

interface AlertsPageProps {
  farm: Farm;
  onAlertsChanged: () => void;
}

export function AlertsPage({ farm, onAlertsChanged }: AlertsPageProps) {
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [filter, setFilter] = useState<"all" | "active" | "critical">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAlerts = async () => {
    setLoading(true);
    try {
      setError(null);
      const rows = await api.getAlerts(farm.id);
      setAlerts(rows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load alerts.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAlerts();
  }, [farm.id]);

  const handleEvaluate = async () => {
    try {
      await api.evaluateAlerts(farm.id);
      await loadAlerts();
      onAlertsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evaluation failed.");
    }
  };

  const handleAck = async (id: number) => {
    try {
      await api.acknowledgeAlert(id);
      await loadAlerts();
      onAlertsChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Acknowledge failed.");
    }
  };

  const filtered = alerts.filter((a) => {
    if (filter === "active") return !a.is_acknowledged;
    if (filter === "critical") return a.severity === "critical";
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Bell className="h-5 w-5 text-emerald-700" /> Alerts & Field Notifications
          </h1>
          <p className="text-xs text-slate-600">
            Monitors low moisture, high heat, unsuitable pH, excessive water usage, and critical conditions.
          </p>
        </div>

        <button
          type="button"
          onClick={handleEvaluate}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Run Threshold Check
        </button>
      </div>

      <div className="flex gap-2">
        {(["all", "active", "critical"] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setFilter(tab)}
            className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold capitalize cursor-pointer ${
              filter === tab
                ? "bg-emerald-700 text-white"
                : "bg-white border border-emerald-200 text-slate-700"
            }`}
          >
            {tab} Alerts
          </button>
        ))}
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {loading ? (
        <p className="text-sm text-slate-500">Loading alerts...</p>
      ) : filtered.length === 0 ? (
        <div className="agri-card p-6 text-sm text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-5 w-5" /> No alerts in this view.
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((a) => (
            <div
              key={a.id}
              className={`agri-card p-4 flex flex-wrap items-center justify-between gap-3 ${
                a.is_acknowledged ? "opacity-70" : "border-amber-300"
              }`}
            >
              <div className="flex items-start gap-3">
                <AlertTriangle
                  className={`h-5 w-5 mt-0.5 shrink-0 ${
                    a.severity === "critical" ? "text-red-600" : "text-amber-600"
                  }`}
                />
                <div className="text-xs space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-slate-900">{a.title}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full uppercase text-[10px] font-bold ${
                        a.severity === "critical" ? "bg-red-100 text-red-700" : "bg-amber-100 text-amber-800"
                      }`}
                    >
                      {a.severity}
                    </span>
                  </div>
                  <p className="text-slate-700">{a.message}</p>
                  <p className="text-slate-500">
                    Measured: {a.metric_value} (Threshold: {a.threshold_value}) ·{" "}
                    {new Date(a.created_at).toLocaleString()}
                  </p>
                </div>
              </div>

              {!a.is_acknowledged ? (
                <button
                  type="button"
                  onClick={() => handleAck(a.id)}
                  className="px-3 py-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 text-xs font-semibold cursor-pointer"
                >
                  Acknowledge
                </button>
              ) : (
                <span className="text-xs font-semibold text-emerald-700">Acknowledged</span>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
