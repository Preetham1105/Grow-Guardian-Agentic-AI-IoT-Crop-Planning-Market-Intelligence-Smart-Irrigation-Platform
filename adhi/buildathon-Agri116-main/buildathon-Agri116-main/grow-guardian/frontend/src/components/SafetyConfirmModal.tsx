import { useState } from "react";
import { AlertTriangle, ShieldCheck, X } from "lucide-react";

interface SafetyConfirmModalProps {
  open: boolean;
  isSimulated: boolean;
  onClose: () => void;
  onConfirm: (safetyCode: string, notes: string) => Promise<void>;
}

export function SafetyConfirmModal({
  open,
  isSimulated,
  onClose,
  onConfirm,
}: SafetyConfirmModalProps) {
  const [safetyCode, setSafetyCode] = useState("");
  const [acknowledged, setAcknowledged] = useState(false);
  const [notes, setNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!acknowledged) {
      setError("Please verify physical lines & check the authorization confirmation box.");
      return;
    }
    setSubmitting(true);
    try {
      await onConfirm(safetyCode, notes);
      setSafetyCode("");
      setAcknowledged(false);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Pump authorization failed.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs">
      <div className="w-full max-w-md rounded-2xl bg-white border border-emerald-200 shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 bg-emerald-950 text-white">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-emerald-300" />
            <h3 className="font-semibold text-sm">Pump Authorization Interlock</h3>
          </div>
          <button type="button" onClick={onClose} className="text-emerald-200 hover:text-white cursor-pointer">
            <X className="h-5 w-5" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="p-5 space-y-4">
          <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-xs text-amber-900 flex gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-600" />
            <div>
              <p className="font-semibold">
                Target Mode: {isSimulated ? "SIMULATED PUMP" : "PHYSICAL ESP32 RELAY PUMP"}
              </p>
              <p className="mt-0.5">
                Switching ON switches pump to Manual control so Automatic mode will not override your command.
              </p>
            </div>
          </div>

          {error && (
            <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs font-medium text-red-700">
              {error}
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Safety Confirmation Code (<code className="bg-slate-100 px-1 rounded">CONFIRM-PUMP</code>)
            </label>
            <input
              type="text"
              required
              value={safetyCode}
              onChange={(e) => setSafetyCode(e.target.value)}
              placeholder="CONFIRM-PUMP"
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm font-mono focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Operator Note (optional)</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="e.g., Drip manifold checked"
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:border-emerald-600 focus:outline-none"
            />
          </div>

          <label className="flex items-start gap-2.5 text-xs text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(e) => setAcknowledged(e.target.checked)}
              className="mt-0.5 rounded border-slate-300"
            />
            <span>I explicitly authorize turning ON the water pump under max-runtime protection.</span>
          </label>

          <div className="flex justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-xl border border-slate-200 text-xs font-semibold text-slate-700 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="px-4 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold cursor-pointer"
            >
              {submitting ? "Activating..." : "Authorize & Turn ON Pump"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
