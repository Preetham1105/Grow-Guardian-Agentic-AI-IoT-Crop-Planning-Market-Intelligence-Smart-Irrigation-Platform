import { useState, type ReactNode } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Droplets,
  FileSpreadsheet,
  LayoutDashboard,
  Leaf,
  LogOut,
  Menu,
  Settings,
  ShoppingBasket,
  Sprout,
  TrendingUp,
  Wheat,
  X,
} from "lucide-react";
import type { AuthSession, PageKey } from "../types/growGuardian";

interface LayoutProps {
  activePage: PageKey;
  onNavigate: (page: PageKey) => void;
  session: AuthSession;
  unreadAlerts: number;
  simulationEnabled: boolean;
  ollamaOnline: boolean;
  onLogout: () => void;
  children: ReactNode;
}

const NAV_ITEMS: Array<{ key: PageKey; label: string; icon: ReactNode }> = [
  { key: "dashboard", label: "Main Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
  { key: "sensors", label: "Live Sensor Monitoring", icon: <Activity className="h-4 w-4" /> },
  { key: "pump", label: "Smart Irrigation Control", icon: <Droplets className="h-4 w-4" /> },
  { key: "market", label: "Vegetable Market Prices", icon: <ShoppingBasket className="h-4 w-4" /> },
  { key: "analytics", label: "Price Analytics & Graphs", icon: <TrendingUp className="h-4 w-4" /> },
  { key: "crops", label: "AI Crop Recommendation", icon: <Wheat className="h-4 w-4" /> },
  { key: "assistant", label: "AI Agricultural Assistant", icon: <Bot className="h-4 w-4" /> },
  { key: "resources", label: "Resource Optimization", icon: <Leaf className="h-4 w-4" /> },
  { key: "alerts", label: "Alerts & Notifications", icon: <Bell className="h-4 w-4" /> },
  { key: "reports", label: "Reports", icon: <FileSpreadsheet className="h-4 w-4" /> },
  { key: "settings", label: "Settings", icon: <Settings className="h-4 w-4" /> },
];

export function Layout({
  activePage,
  onNavigate,
  session,
  unreadAlerts,
  simulationEnabled,
  ollamaOnline,
  onLogout,
  children,
}: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const navContent = (
    <div className="flex h-full flex-col justify-between bg-[#0D3B26] text-emerald-50">
      <div>
        <div className="flex items-center justify-between px-5 py-5 border-b border-emerald-800/70">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-emerald-400 text-emerald-950 shadow-sm">
              <Sprout className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold text-white tracking-tight">Grow Guardian</p>
              <p className="text-[11px] text-emerald-300">Agentic Agri-IoT</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden text-emerald-200 cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="p-3 space-y-1 overflow-y-auto max-h-[calc(100vh-190px)]">
          {NAV_ITEMS.map((item) => {
            const active = activePage === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => {
                  onNavigate(item.key);
                  setMobileOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3 py-2.5 rounded-xl text-xs sm:text-sm font-medium transition cursor-pointer ${
                  active
                    ? "bg-emerald-400 text-emerald-950 font-semibold shadow-sm"
                    : "text-emerald-100/90 hover:bg-emerald-800/60 hover:text-white"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  {item.label}
                </span>
                {item.key === "alerts" && unreadAlerts > 0 && (
                  <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-red-500 text-white">
                    {unreadAlerts}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="p-4 border-t border-emerald-800/70 space-y-2.5">
        <div className="rounded-xl bg-emerald-900/70 p-3 text-xs space-y-0.5">
          <p className="font-semibold text-white truncate">{session.displayName}</p>
          <p className="text-emerald-300 truncate">{session.email}</p>
          <p className="text-[10px] uppercase tracking-wider text-emerald-400">
            {session.mode === "firebase" ? "Firebase Auth" : "Demo Session"}
          </p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="w-full flex items-center justify-center gap-2 py-2 rounded-xl bg-emerald-800/80 hover:bg-emerald-700 text-xs font-semibold text-white cursor-pointer"
        >
          <LogOut className="h-4 w-4" /> Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex">
      <aside className="hidden lg:block w-68 shrink-0 sticky top-0 h-screen">{navContent}</aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-72 h-full">{navContent}</div>
          <div className="flex-1 bg-black/40" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 bg-white/80 backdrop-blur border-b border-emerald-100 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-xl border border-emerald-200 text-emerald-900 cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-xs sm:text-sm font-semibold text-emerald-950">
              <BarChart3 className="h-4 w-4 text-emerald-700 hidden sm:inline" />
              <span>Mandya, Karnataka · Precision Agriculture & Market Intelligence</span>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold">
            <span
              className={`px-2.5 py-1 rounded-full border ${
                simulationEnabled
                  ? "bg-teal-50 text-teal-800 border-teal-200"
                  : "bg-emerald-50 text-emerald-800 border-emerald-200"
              }`}
            >
              {simulationEnabled ? "Hardware Simulation Mode" : "ESP32 Hardware Mode"}
            </span>
            <span
              className={`px-2.5 py-1 rounded-full border ${
                ollamaOnline
                  ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                  : "bg-amber-50 text-amber-800 border-amber-200"
              }`}
            >
              {ollamaOnline ? "Ollama LLM Online" : "Ollama Offline (Tool Mode)"}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
