import { useState } from "react";
import {
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signInWithPopup,
} from "firebase/auth";
import { KeyRound, Leaf, ShieldCheck, Sprout } from "lucide-react";
import { auth, googleProvider } from "../lib/firebase";
import type { AuthSession } from "../types/growGuardian";

interface AuthPageProps {
  onAuthenticated: (session: AuthSession) => void;
}

export function AuthPage({ onAuthenticated }: AuthPageProps) {
  const [mode, setMode] = useState<"signin" | "register">("signin");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      if (mode === "signin") {
        const cred = await signInWithEmailAndPassword(auth, email.trim(), password);
        onAuthenticated({
          uid: cred.user.uid,
          email: cred.user.email || email.trim(),
          displayName: cred.user.displayName || "Grow Guardian Farmer",
          mode: "firebase",
        });
      } else {
        const cred = await createUserWithEmailAndPassword(auth, email.trim(), password);
        onAuthenticated({
          uid: cred.user.uid,
          email: cred.user.email || email.trim(),
          displayName: fullName.trim() || "Grow Guardian Farmer",
          mode: "firebase",
        });
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Firebase sign-in failed.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const handleGoogleSignIn = async () => {
    setError(null);
    setLoading(true);
    try {
      const cred = await signInWithPopup(auth, googleProvider);
      onAuthenticated({
        uid: cred.user.uid,
        email: cred.user.email || "google-farmer@growguardian.io",
        displayName: cred.user.displayName || "Grow Guardian Farmer",
        mode: "firebase",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Google Sign-In failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleDemoLogin = async () => {
    setError(null);
    setLoading(true);
    try {
      const cred = await signInWithEmailAndPassword(auth, "polyhouse299@gmail.com", "Polyhouse@123");
      onAuthenticated({
        uid: cred.user.uid,
        email: cred.user.email || "polyhouse299@gmail.com",
        displayName: "Ramesh Gowda (Mandya Plot)",
        mode: "firebase",
      });
    } catch {
      onAuthenticated({
        uid: "demo-farmer-01",
        email: "polyhouse299@gmail.com",
        displayName: "Ramesh Gowda (Demo Mode)",
        mode: "demo_offline",
      });
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-gradient-to-br from-[#EAF6ED] via-[#F5FBF7] to-[#D9EFE0]">
      <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-2 rounded-3xl bg-white shadow-2xl border border-emerald-100 overflow-hidden">
        <div className="bg-[#0D3B26] text-white p-8 flex flex-col justify-between">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-emerald-800/80 text-emerald-200 text-xs font-semibold">
              <Sprout className="h-4 w-4" /> Grow Guardian v2.0
            </div>
            <h1 className="mt-5 text-2xl sm:text-3xl font-bold leading-tight">
              Agentic AI-Based IoT System for Sustainable Crop Planning
            </h1>
            <p className="mt-3 text-sm text-emerald-100/90 leading-relaxed">
              Monitor ESP32 fields in real time, automate threshold irrigation safely, track Karnataka APMC vegetable
              prices, and forecast market profits with Scikit-learn & Ollama AI.
            </p>
          </div>
          <div className="mt-8 space-y-3 text-xs text-emerald-100">
            <div className="flex items-center gap-2.5">
              <Leaf className="h-4 w-4 text-emerald-300 shrink-0" />
              <span>Firebase Authentication + Firebase Realtime Database</span>
            </div>
            <div className="flex items-center gap-2.5">
              <ShieldCheck className="h-4 w-4 text-emerald-300 shrink-0" />
              <span>Strict Automatic/Manual Pump Safety & Max-Runtime Guard</span>
            </div>
          </div>
        </div>

        <div className="p-8">
          <div className="flex gap-2 p-1 rounded-xl bg-emerald-50 mb-5">
            <button
              type="button"
              onClick={() => setMode("signin")}
              className={`flex-1 py-2 text-xs sm:text-sm font-semibold rounded-lg cursor-pointer ${
                mode === "signin" ? "bg-white text-emerald-950 shadow-xs" : "text-emerald-700"
              }`}
            >
              Firebase Sign In
            </button>
            <button
              type="button"
              onClick={() => setMode("register")}
              className={`flex-1 py-2 text-xs sm:text-sm font-semibold rounded-lg cursor-pointer ${
                mode === "register" ? "bg-white text-emerald-950 shadow-xs" : "text-emerald-700"
              }`}
            >
              Register Farmer
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Farmer Name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Ramesh Gowda"
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
            )}
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="farmer@example.com"
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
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
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
            </div>

            {error && (
              <div className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700">{error}</div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-2.5 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-sm font-semibold cursor-pointer"
            >
              {loading ? "Connecting..." : mode === "signin" ? "Sign In" : "Create Account"}
            </button>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
              <button
                type="button"
                onClick={handleGoogleSignIn}
                disabled={loading}
                className="py-2 px-3 rounded-xl border border-slate-200 hover:bg-slate-50 text-xs font-semibold text-slate-800 cursor-pointer"
              >
                Continue with Google
              </button>
              <button
                type="button"
                onClick={handleDemoLogin}
                disabled={loading}
                className="py-2 px-3 rounded-xl border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-xs font-semibold text-emerald-900 inline-flex items-center justify-center gap-1.5 cursor-pointer"
              >
                <KeyRound className="h-3.5 w-3.5" /> Quick Demo Access
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
