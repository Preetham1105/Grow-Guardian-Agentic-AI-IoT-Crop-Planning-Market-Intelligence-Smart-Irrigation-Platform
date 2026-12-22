import { useEffect, useState } from "react";
import { Droplets, Lock, ShieldAlert, ShieldCheck, Square } from "lucide-react";
import { SafetyPumpModal } from "../components/SafetyPumpModal";
import { api } from "../lib/api";
import type { Farm, IrrigationHistoryItem, IrrigationPlan } from "../types/agri";

interface SmartIrrigationPageProps {
  farm: Farm;
  onFarmUpdated: () => void;
}

export function SmartIrrigationPage({ farm, onFarmUpdated }: SmartIrrigationPageProps) {
  const [plan, setPlan] = useState<IrrigationPlan | null>(null);
  const [history, setHistory] = useState<IrrigationHistoryItem[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadIrrigation = async () => {
    try {
      setError(null);
      const [p, h] = await Promise.all([
        api.getIrrigationPlan(farm.id),
        api.getIrrigationHistory(farm.id),
      ]);
      setPlan(p);
      setHistory(h);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load irrigation data.");
    }
  };

  useEffect(() => {
    loadIrrigation();
  }, [farm.id, farm.pump_active, farm.pump_safety_armed]);

  const toggleSafetyArm = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.setPumpSafetyArm(farm.id, !farm.pump_safety_armed);
      onFarmUpdated();
      await loadIrrigation();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to toggle safety arm.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmStart = async (durationMinutes: number, safetyCode: string, notes: string) => {
    await api.authorizePump(farm.id, {
      action: "start",
      duration_minutes: durationMinutes,
      user_authorized: true,
      safety_code: safetyCode,
      trigger_source: "manual_authorized",
      notes,
    });
    onFarmUpdated();
    await loadIrrigation();
  };

  const handleStopPump = async () => {
    setBusy(true);
    try {
      await api.authorizePump(farm.id, {
        action: "stop",
        duration_minutes: 1,
        user_authorized: true,
        safety_code: "",
        notes: "Operator stopped pump from Smart Irrigation dashboard.",
      });
      onFarmUpdated();
      await loadIrrigation();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to stop pump.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Droplets className="h-5 w-5 text-emerald-700" /> Smart Irrigation & Pump Safety Control
          </h1>
          <p className="text-xs text-slate-600">
            Simulated pump controller with strict hardware safety interlock and explicit operator authorization.
          </p>
        </div>

        <button
          type="button"
          onClick={toggleSafetyArm}
          disabled={busy}
          className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-semibold border cursor-pointer ${
            farm.pump_safety_armed
              ? "bg-amber-50 text-amber-900 border-amber-300"
              : "bg-emerald-50 text-emerald-900 border-emerald-200"
          }`}
        >
          {farm.pump_safety_armed ? <ShieldCheck className="h-4 w-4 text-amber-700" /> : <Lock className="h-4 w-4" />}
          {farm.pump_safety_armed ? "Safety Interlock: ARMED (Click to Disarm)" : "Safety Interlock: DISARMED (Arm Pump)"}
        </button>
      </div>

      {error && (
        <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
      )}

      {plan && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="agri-card p-5 lg:col-span-2 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="font-semibold text-slate-900">Soil Moisture & Irrigation Analysis</h2>
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                {plan.data_type_note}
              </span>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-xl bg-emerald-50 p-3">
                <p className="text-slate-500">Measured Moisture</p>
                <p className="text-lg font-bold text-emerald-950">{plan.measured_soil_moisture}%</p>
              </div>
              <div className="rounded-xl bg-emerald-50 p-3">
                <p className="text-slate-500">Target / Min</p>
                <p className="text-lg font-bold text-slate-900">
                  {plan.moisture_target}% / {plan.moisture_min_threshold}%
                </p>
              </div>
              <div className="rounded-xl bg-amber-50 p-3">
                <p className="text-slate-500">Est. Duration</p>
                <p className="text-lg font-bold text-amber-900">{plan.recommended_duration_minutes} min</p>
              </div>
              <div className="rounded-xl bg-sky-50 p-3">
                <p className="text-slate-500">Est. Water</p>
                <p className="text-lg font-bold text-sky-900">{plan.estimated_water_liters} L</p>
              </div>
            </div>

            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-700">
              <p className="font-semibold text-slate-900 mb-1">Decision Rationale</p>
              {plan.reason}
            </div>
          </div>

          <div className="agri-card p-5 flex flex-col justify-between gap-4">
            <div className="space-y-2">
              <h2 className="font-semibold text-slate-900">Simulated / Relay Pump Control</h2>
              <div className="flex items-center justify-between rounded-xl bg-emerald-50 p-3 text-xs">
                <span>Pump Status</span>
                <span
                  className={`font-bold px-2.5 py-0.5 rounded-full ${
                    farm.pump_active ? "bg-sky-600 text-white" : "bg-slate-200 text-slate-800"
                  }`}
                >
                  {farm.pump_active ? "RUNNING (SIMULATED)" : "OFF"}
                </span>
              </div>
              <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-[11px] text-amber-900 flex gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 text-amber-700" />
                <span>
                  Autonomous AI never activates real relays without Safety Arm + Operator Code (`CONFIRM-IRRIGATE`).
                </span>
              </div>
            </div>

            <div className="space-y-2">
              {!farm.pump_active ? (
                <button
                  type="button"
                  onClick={() => setModalOpen(true)}
                  disabled={!farm.pump_safety_armed}
                  className="w-full py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-45 text-white text-sm font-semibold cursor-pointer"
                >
                  {farm.pump_safety_armed ? "Authorize & Start Irrigation" : "Arm Safety Interlock First"}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={handleStopPump}
                  disabled={busy}
                  className="w-full py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer"
                >
                  <Square className="h-4 w-4" /> Stop Active Pump
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* History */}
      <div className="agri-card overflow-x-auto">
        <div className="px-5 py-4 border-b border-emerald-100">
          <h2 className="font-semibold text-slate-900">Irrigation & Safety Audit History</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-emerald-50 text-emerald-900">
            <tr>
              <th className="p-3">Started At</th>
              <th className="p-3">Status</th>
              <th className="p-3">Safety Verified</th>
              <th className="p-3">Duration (min)</th>
              <th className="p-3">Est. Water (L)</th>
              <th className="p-3">Moisture Before → After</th>
              <th className="p-3">Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {history.map((item) => (
              <tr key={item.id}>
                <td className="p-3">{new Date(item.started_at).toLocaleString()}</td>
                <td className="p-3">
                  <span
                    className={`px-2 py-0.5 rounded-full font-semibold ${
                      item.pump_status === "blocked"
                        ? "bg-red-100 text-red-700"
                        : item.pump_status === "running"
                        ? "bg-sky-100 text-sky-700"
                        : "bg-emerald-100 text-emerald-800"
                    }`}
                  >
                    {item.pump_status}
                  </span>
                </td>
                <td className="p-3">{item.safety_verified ? "Verified" : "Blocked"}</td>
                <td className="p-3">{item.actual_duration_minutes}</td>
                <td className="p-3">{item.estimated_water_liters}</td>
                <td className="p-3">
                  {item.soil_moisture_before}% → {item.soil_moisture_after ?? "--"}%
                </td>
                <td className="p-3 text-slate-600">{item.notes}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <SafetyPumpModal
        open={modalOpen}
        recommendedMinutes={plan?.recommended_duration_minutes || 15}
        estimatedLiters={plan?.estimated_water_liters || 0}
        moistureBefore={plan?.measured_soil_moisture || 45}
        safetyArmed={farm.pump_safety_armed}
        onClose={() => setModalOpen(false)}
        onConfirmStart={handleConfirmStart}
      />
    </div>
  );
}
