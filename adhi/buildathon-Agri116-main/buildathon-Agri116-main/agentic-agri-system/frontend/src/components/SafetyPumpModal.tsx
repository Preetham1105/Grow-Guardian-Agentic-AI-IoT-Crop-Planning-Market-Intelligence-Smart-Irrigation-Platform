import { useState } from "react";
import { AlertTriangle, ShieldCheck, X } from "lucide-react";

interface SafetyPumpModalProps {
  open: boolean;
  recommendedMinutes: number;
  estimatedLiters: number;
  moistureBefore: number;
  safetyArmed: boolean;
  onClose: () => void;
  onConfirmStart: (durationMinutes: number, safetyCode: string, notes: string) => Promise<void>;
}

export function SafetyPumpModal({
  open,
  recommendedMinutes,
  estimatedLiters,
  moistureBefore,
  safetyArmed,
  onClose,
  onConfirmStart,
}: SafetyPumpModalProps) {
  const [duration, setDuration] = useState<number>(Math.max(5, recommendedMinutes || 12));
  const [safetyCode, setSafetyCode] = useState("");
  const [acknowledged, setAcknowledged] = useState(false);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!safetyArmed) {
      setError("Hardware Safety Interlock is currently DISARMED. Arm it first.");
      return;
    }
    if (!acknowledged) {
      setError("Please check the operator authorization confirmation box.");
      return;
    }
    setSubmitting(true);
    try {
      await onConfirmStart(duration, safetyCode, notes);
      setSafetyCode("");
      setAcknowledged(false);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to authorize pump.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-2xl bg-white border border-emerald-200 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 bg-emerald-900 text-white">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-300" />
            <h3 className="font-semibold">Pump Authorization & Safety Gate</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-emerald-200 hover:text-white cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900 flex gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
            <div>
              <p className="font-semibold">Explicit Human Safety Authorization Required</p>
              <p className="mt-0.5">
                Current moisture: <strong>{moistureBefore.toFixed(1)}%</strong>. Estimated plan:{" "}
                <strong>{estimatedLiters.toFixed(0)} L</strong>. Verify field valves before energizing relay.
              </p>
            </div>
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700 font-medium">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Irrigation Duration (minutes)
            </label>
            <input
              type="number"
              min={1}
              max={180}
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Safety Confirmation Code (enter <code className="bg-slate-100 px-1 rounded">CONFIRM-IRRIGATE</code>)
            </label>
            <input
              type="text"
              required
              placeholder="CONFIRM-IRRIGATE"
              value={safetyCode}
              onChange={(e) => setSafetyCode(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-mono focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Operator Notes (optional)
            </label>
            <input
              type="text"
              placeholder="e.g., Drip Zone A visual check passed"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(e) => setAcknowledged(e.target.checked)}
              className="mt-0.5 rounded border-slate-300 text-emerald-700 focus:ring-emerald-600"
            />
            <span>
              I confirm that field lines are clear and I explicitly authorize activating the simulated/relay pump for{" "}
              <strong>{duration} minutes</strong>.
            </span>
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl border border-slate-200 text-sm font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting || !safetyArmed}
              className="px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 disabled:opacity-50 text-white text-sm font-semibold cursor-pointer"
            >
              {submitting ? "Authorizing..." : "Authorize & Start Pump"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
