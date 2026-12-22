import { useEffect, useState } from "react";
import { AlertOctagon, Droplets, Power, ShieldAlert, ShieldCheck, Square } from "lucide-react";
import { SafetyConfirmModal } from "../components/SafetyConfirmModal";
import { api } from "../lib/api";
import type { ConnectionStatus, FarmProfile, IrrigationEvent, PumpControlState, SensorReading } from "../types/growGuardian";

interface PumpControlPageProps {
  operatorEmail: string;
}

export function PumpControlPage({ operatorEmail }: PumpControlPageProps) {
  const [pump, setPump] = useState<PumpControlState | null>(null);
  const [farm, setFarm] = useState<FarmProfile | null>(null);
  const [sensor, setSensor] = useState<SensorReading | null>(null);
  const [conn, setConn] = useState<ConnectionStatus | null>(null);
  const [history, setHistory] = useState<IrrigationEvent[]>([]);
  const [modalOpen, setModalOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    try {
      setError(null);
      const res = await api.getPumpStatus();
      setPump(res.pump);
      setFarm(res.farm);
      setSensor(res.latest_sensor);
      setConn(res.connection_status);
      setHistory(res.history);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load pump controls.");
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 8000);
    return () => clearInterval(timer);
  }, []);

  const switchMode = async (mode: "auto" | "manual") => {
    setBusy(true);
    setError(null);
    try {
      await api.switchPumpMode(mode);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Mode switch failed.");
    } finally {
      setBusy(false);
    }
  };

  const handlePumpOff = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.sendPumpCommand({ action: "off", operator_email: operatorEmail });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to turn OFF pump.");
    } finally {
      setBusy(false);
    }
  };

  const handleEmergencyStop = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.sendPumpCommand({ action: "emergency_stop", operator_email: operatorEmail });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Emergency stop failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleResetEmergency = async () => {
    setBusy(true);
    try {
      await api.sendPumpCommand({ action: "reset_emergency", operator_email: operatorEmail });
      await load();
    } finally {
      setBusy(false);
    }
  };

  const handleAuthorizedOn = async (safetyCode: string, notes: string) => {
    await api.sendPumpCommand({
      action: "on",
      user_authorized: true,
      safety_code: safetyCode,
      operator_email: operatorEmail,
      notes,
    });
    await load();
  };

  if (!pump || !farm) {
    return <div className="gg-card p-6 text-sm">Loading smart water pump controller...</div>;
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-emerald-950 flex items-center gap-2">
            <Droplets className="h-5 w-5 text-emerald-700" /> Smart Water Pump Control
          </h1>
          <p className="text-xs text-slate-600">
            Dual Automatic & Manual irrigation control with max runtime limit, ESP32 disconnect fail-safe & emergency shutdown.
          </p>
        </div>

        <button
          type="button"
          onClick={handleEmergencyStop}
          disabled={busy}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-bold shadow cursor-pointer"
        >
          <AlertOctagon className="h-4 w-4" /> EMERGENCY STOP
        </button>
      </div>

      {error && <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>}

      {pump.emergency_stop && (
        <div className="rounded-2xl bg-red-50 border border-red-300 p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-red-900">
            <p className="font-bold text-sm">EMERGENCY STOP LATCHED</p>
            <p>All pump operations are locked OFF until an operator clears the safety lock.</p>
          </div>
          <button
            type="button"
            onClick={handleResetEmergency}
            className="px-4 py-2 rounded-xl bg-red-700 hover:bg-red-800 text-white text-xs font-semibold cursor-pointer"
          >
            Clear Emergency Lock
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Status & Mode Card */}
        <div className="gg-card p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold text-sm text-slate-900">Operating Mode & Status</h2>
            <span
              className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold ${
                pump.is_simulated ? "bg-teal-100 text-teal-800" : "bg-emerald-100 text-emerald-800"
              }`}
            >
              {pump.is_simulated ? "SIMULATED PUMP" : "ESP32 HARDWARE"}
            </span>
          </div>

          <div className="flex gap-2 p-1 rounded-xl bg-emerald-50">
            <button
              type="button"
              disabled={busy}
              onClick={() => switchMode("auto")}
              className={`flex-1 py-2 rounded-lg text-xs font-semibold cursor-pointer ${
                pump.mode === "auto" ? "bg-emerald-700 text-white" : "text-emerald-900"
              }`}
            >
              Automatic Mode
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => switchMode("manual")}
              className={`flex-1 py-2 rounded-lg text-xs font-semibold cursor-pointer ${
                pump.mode === "manual" ? "bg-emerald-700 text-white" : "text-emerald-900"
              }`}
            >
              Manual Mode
            </button>
          </div>

          <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs space-y-1.5">
            <div className="flex justify-between">
              <span>Current Pump State:</span>
              <strong className={pump.pump_on ? "text-sky-700" : "text-slate-700"}>
                {pump.pump_on ? "RUNNING (ON)" : "OFF"}
              </strong>
            </div>
            <div className="flex justify-between">
              <span>Soil Moisture:</span>
              <strong>{sensor ? `${sensor.soil_moisture}%` : "--"}</strong>
            </div>
            <div className="flex justify-between">
              <span>Auto Turn-ON / Target:</span>
              <strong>
                &lt; {farm.moisture_min_threshold}% → {farm.moisture_target}%
              </strong>
            </div>
            <div className="flex justify-between">
              <span>Max Runtime Guard:</span>
              <strong>{pump.max_runtime_minutes} min</strong>
            </div>
            <div className="flex justify-between">
              <span>ESP32 Connection:</span>
              <strong>{conn?.status_label || "Checking"}</strong>
            </div>
          </div>

          <p className="text-xs text-slate-600 bg-emerald-50/70 rounded-xl p-3">{pump.last_reason}</p>
        </div>

        {/* Manual Pump Control Panel */}
        <div className="gg-card p-5 space-y-4">
          <h2 className="font-semibold text-sm text-slate-900">Manual Pump Commands</h2>
          <p className="text-xs text-slate-600">
            In Manual mode, Automatic moisture rules never override your ON/OFF state. Switching ON requires explicit
            safety code authorization (<code className="bg-slate-100 px-1 rounded">CONFIRM-PUMP</code>).
          </p>

          <div className="grid grid-cols-2 gap-3">
            <button
              type="button"
              onClick={() => setModalOpen(true)}
              disabled={busy || pump.emergency_stop}
              className="py-3 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-45 text-white text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Power className="h-4 w-4" /> Pump ON
            </button>
            <button
              type="button"
              onClick={handlePumpOff}
              disabled={busy}
              className="py-3 rounded-xl bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold flex items-center justify-center gap-1.5 cursor-pointer"
            >
              <Square className="h-4 w-4" /> Pump OFF
            </button>
          </div>

          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900 space-y-1">
            <p className="font-semibold flex items-center gap-1.5">
              <ShieldAlert className="h-4 w-4" /> Safety Guarantees Enforced
            </p>
            <ul className="list-disc pl-4 space-y-0.5 text-[11px]">
              <li>Physical relay blocked if ESP32 connection drops.</li>
              <li>Automatic shutdown if runtime exceeds {pump.max_runtime_minutes} minutes.</li>
              <li>Clear separation between simulated pump and live ESP32 relay.</li>
            </ul>
          </div>
        </div>

        {/* Crop Threshold Quick Info */}
        <div className="gg-card p-5 space-y-3">
          <h2 className="font-semibold text-sm text-slate-900 flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4 text-emerald-700" /> Crop Irrigation Profile
          </h2>
          <div className="text-xs space-y-2 text-slate-700">
            <p>
              Selected Crop: <strong className="text-emerald-900">{farm.current_crop}</strong>
            </p>
            <p>
              Soil Type: <strong>{farm.soil_type}</strong>
            </p>
            <p>
              Water Tank Reserve: <strong>{Math.round(farm.water_tank_liters).toLocaleString()} L</strong>
            </p>
            <p className="text-slate-500">
              In Automatic Mode, Grow Guardian runs irrigation only when moisture drops below{" "}
              <strong>{farm.moisture_min_threshold}%</strong> and halts cleanly once moisture reaches{" "}
              <strong>{farm.moisture_target}%</strong>.
            </p>
          </div>
        </div>
      </div>

      {/* Irrigation History */}
      <div className="gg-card overflow-x-auto">
        <div className="px-5 py-3.5 border-b border-emerald-100">
          <h2 className="font-semibold text-sm text-slate-900">Irrigation & Safety Audit Log</h2>
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-emerald-50 text-emerald-950">
            <tr>
              <th className="p-3">Started</th>
              <th className="p-3">Mode</th>
              <th className="p-3">Pump Type</th>
              <th className="p-3">Status</th>
              <th className="p-3">Duration</th>
              <th className="p-3">Est. Water</th>
              <th className="p-3">Moisture</th>
              <th className="p-3">Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {history.map((ev) => (
              <tr key={ev.id}>
                <td className="p-3">{new Date(ev.started_at).toLocaleString()}</td>
                <td className="p-3">{ev.mode}</td>
                <td className="p-3">{ev.pump_mode}</td>
                <td className="p-3 font-semibold">{ev.status}</td>
                <td className="p-3">{ev.duration_minutes} min</td>
                <td className="p-3">{ev.estimated_water_liters} L</td>
                <td className="p-3">
                  {ev.moisture_before}% → {ev.moisture_after ?? "--"}%
                </td>
                <td className="p-3 text-slate-600">{ev.notes}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <SafetyConfirmModal
        open={modalOpen}
        isSimulated={pump.is_simulated}
        onClose={() => setModalOpen(false)}
        onConfirm={handleAuthorizedOn}
      />
    </div>
  );
}
