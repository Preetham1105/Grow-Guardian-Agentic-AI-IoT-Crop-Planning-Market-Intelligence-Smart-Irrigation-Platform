import { useState } from "react";
import { Leaf, ShieldCheck, Sprout } from "lucide-react";
import { api, setAuthToken } from "../lib/api";
import type { User } from "../types/agri";

interface AuthPageProps {
  onAuthenticated: (user: User) => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"farmer" | "agronomist">("farmer");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const resp =
        mode === "login"
          ? await api.login({ email, password })
          : await api.register({ full_name: fullName, email, password, role });
      setAuthToken(resp.access_token);
      onAuthenticated(resp.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const fillDemoAccount = () => {
    setMode("login");
    setEmail("farmer@agriai.local");
    setPassword("Farmer@123");
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-[#EDF7EF] via-[#F6FBF7] to-[#E2F2E6] flex items-center justify-center p-4">
      <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-2 rounded-3xl bg-white shadow-xl border border-emerald-100 overflow-hidden">
        <div className="bg-[#0F3D28] text-white p-8 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-2.5 px-3 py-1.5 rounded-full bg-emerald-800/80 text-emerald-200 text-xs font-semibold">
              <Sprout className="h-4 w-4" /> Smart Precision Agriculture
            </div>
            <h1 className="mt-6 text-2xl sm:text-3xl font-bold leading-tight">
              Agentic AI-Based IoT System for Sustainable Crop Planning
            </h1>
            <p className="mt-3 text-sm text-emerald-100/90 leading-relaxed">
              Real-time ESP32 field telemetry, Scikit-learn crop suitability, local Ollama tool-calling intelligence,
              and safety-interlocked smart irrigation.
            </p>
          </div>

          <div className="mt-8 space-y-3 text-xs text-emerald-100">
            <div className="flex items-center gap-2.5">
              <Leaf className="h-4 w-4 text-emerald-300 shrink-0" />
              <span>Measured sensor metrics separated from estimated recommendations</span>
            </div>
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 text-emerald-300 shrink-0" />
              <span>Hardware-safe water pump authorization interlock</span>
            </div>
          </div>
        </div>

        <div className="p-8">
          <div className="flex gap-2 p-1 bg-emerald-50 rounded-xl mb-6">
            <button
              type="button"
              onClick={() => setMode("login")}
              className={`flex-1 py-2 text-sm font-semibold rounded-lg transition cursor-pointer ${
                mode === "login" ? "bg-white text-emerald-900 shadow-xs" : "text-emerald-700"
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`flex-1 py-2 text-sm font-semibold rounded-lg transition cursor-pointer ${
                mode === "register" ? "bg-white text-emerald-900 shadow-xs" : "text-emerald-700"
              }`}
            >
              Create Account
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Priya Nair"
                    className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-emerald-600 focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Role</label>
                  <select
                    value={role}
                    onChange={(e) => setRole(e.target.value as "farmer" | "agronomist")}
                    className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-emerald-600 focus:outline-none"
                  >
                    <option value="farmer">Farmer / Plot Operator</option>
                    <option value="agronomist">Agronomist</option>
                  </select>
                </div>
              </>
            )}

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="farmer@agriai.local"
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Password</label>
              <input
                type="password"
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-emerald-600 focus:outline-none"
              />
            </div>

            {error && (
              <div className="rounded-xl bg-red-50 border border-red-200 px-3.5 py-2.5 text-xs font-medium text-red-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-semibold transition cursor-pointer disabled:opacity-60"
            >
              {loading ? "Authenticating..." : mode === "login" ? "Sign In to Dashboard" : "Register & Create Farm"}
            </button>

            <button
              type="button"
              onClick={fillDemoAccount}
              className="w-full py-2 rounded-xl border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-900 text-xs font-semibold cursor-pointer"
            >
              Fill Seeded Demo Farmer Account (farmer@agriai.local)
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
