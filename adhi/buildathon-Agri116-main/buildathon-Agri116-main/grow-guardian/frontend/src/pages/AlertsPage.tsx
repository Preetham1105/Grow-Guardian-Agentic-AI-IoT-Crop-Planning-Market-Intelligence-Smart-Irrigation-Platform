import { useEffect, useState } from "react";
import { AlertTriangle, Bell, CheckCircle2, RefreshCw } from "lucide-react";
import { api } from "../lib/api";
import type { AlertRecord } from "../types/growGuardian";

interface AlertsPageProps {
  onAlertsChanged: () => void;
}

export function AlertsPage({ onAlertsChanged }: AlertsPageProps) {
  const [alerts, setAlerts] = useState<AlertRecord[]>([]);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const res = await api.getAlerts();
      setAlerts(res.alerts);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleCheck = async () => {
    await api.evaluateAlerts();
    await load();
    onAlertsChanged();
  };

  const handleAck = async (id: string) => {
    await api.acknowledgeAlert(id);
    await load();
    onAlertsChanged();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Bell className="h-5 w-5 text-emerald-700" /> Alerts & Notifications
          </h1>
          <p className="text-xs text-slate-600">
            Covers low moisture, high temp, unsuitable pH, sensor disconnect, pump runtime, and crop planning alerts.
          </p>
        </div>

        <button
          type="button"
          onClick={handleCheck}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" /> Evaluate Thresholds Now
        </button>
      </div>

      {loading ? (
        <p className="text-sm text-slate-500">Loading alerts...</p>
      ) : alerts.length === 0 ? (
        <div className="gg-card p-6 text-sm text-emerald-800 flex items-center gap-2">
          <CheckCircle2 className="h-5 w-5" /> All farm metrics are healthy.
        </div>
      ) : (
        <div className="space-y-3">
          {alerts.map((a) => (
            <div
              key={a.id}
              className={`gg-card p-4 flex flex-wrap items-center justify-between gap-3 ${
                a.is_acknowledged ? "opacity-65" : "border-amber-300"
              }`}
            >
              <div className="flex items-start gap-3">
                <AlertTriangle
                  className={`h-5 w-5 shrink-0 mt-0.5 ${
                    a.severity === "critical" ? "text-red-600" : a.severity === "warning" ? "text-amber-600" : "text-emerald-700"
                  }`}
                />
                <div className="text-xs space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-sm text-slate-900">{a.title}</span>
                    <span className="px-2 py-0.5 rounded-full uppercase text-[10px] font-bold bg-amber-100 text-amber-900">
                      {a.severity}
                    </span>
                  </div>
                  <p className="text-slate-700">{a.message}</p>
                  <p className="text-slate-500">
                    Value: {a.metric_value} (Threshold: {a.threshold_value}) ·{" "}
                    {new Date(a.created_at).toLocaleString()}
                  </p>
                </div>
              </div>

              {!a.is_acknowledged ? (
                <button
                  type="button"
                  onClick={() => handleAck(a.id)}
                  className="px-3 py-1.5 rounded-xl bg-emerald-50 hover:bg-emerald-100 border border-emerald-200 text-xs font-semibold text-emerald-900 cursor-pointer"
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
