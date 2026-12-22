import { useState, type ReactNode } from "react";
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  CloudSun,
  Droplets,
  FlaskConical,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  Sprout,
  Wheat,
  X,
} from "lucide-react";
import type { Farm, PageKey, User } from "../types/agri";

interface LayoutProps {
  activePage: PageKey;
  onNavigate: (page: PageKey) => void;
  user: User;
  farms: Farm[];
  selectedFarm: Farm | null;
  onSelectFarm: (farmId: number) => void;
  unreadAlertCount: number;
  ollamaOnline: boolean;
  onLogout: () => void;
  children: ReactNode;
}

const NAV_ITEMS: Array<{ key: PageKey; label: string; icon: ReactNode }> = [
  { key: "dashboard", label: "Main Dashboard", icon: <LayoutDashboard className="h-4 w-4" /> },
  { key: "sensors", label: "Live Sensor Monitoring", icon: <Activity className="h-4 w-4" /> },
  { key: "crops", label: "Crop Recommendation", icon: <Wheat className="h-4 w-4" /> },
  { key: "agent", label: "Agentic AI & Chatbot", icon: <Bot className="h-4 w-4" /> },
  { key: "irrigation", label: "Smart Irrigation", icon: <Droplets className="h-4 w-4" /> },
  { key: "fertilizer", label: "Fertilizer Management", icon: <FlaskConical className="h-4 w-4" /> },
  { key: "weather", label: "Weather Monitoring", icon: <CloudSun className="h-4 w-4" /> },
  { key: "alerts", label: "Alerts & Notifications", icon: <Bell className="h-4 w-4" /> },
  { key: "reports", label: "Reports & Analytics", icon: <BarChart3 className="h-4 w-4" /> },
  { key: "settings", label: "Settings", icon: <Settings className="h-4 w-4" /> },
];

export function Layout({
  activePage,
  onNavigate,
  user,
  farms,
  selectedFarm,
  onSelectFarm,
  unreadAlertCount,
  ollamaOnline,
  onLogout,
  children,
}: LayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleNav = (key: PageKey) => {
    onNavigate(key);
    setMobileOpen(false);
  };

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-[#0F3D28] text-emerald-50">
      <div>
        <div className="flex items-center justify-between px-5 py-5 border-b border-emerald-800/70">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-emerald-500 text-emerald-950 shadow-sm">
              <Sprout className="h-5 w-5" />
            </div>
            <div>
              <p className="text-sm font-bold tracking-tight text-white">AgriAgent AI</p>
              <p className="text-[11px] text-emerald-300">Sustainable IoT Platform</p>
            </div>
          </div>
          <button
            type="button"
            className="lg:hidden text-emerald-200 hover:text-white cursor-pointer"
            onClick={() => setMobileOpen(false)}
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = activePage === item.key;
            return (
              <button
                key={item.key}
                type="button"
                onClick={() => handleNav(item.key)}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium transition-colors cursor-pointer ${
                  active
                    ? "bg-emerald-500 text-emerald-950 font-semibold shadow-sm"
                    : "text-emerald-100/90 hover:bg-emerald-800/60 hover:text-white"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  {item.label}
                </span>
                {item.key === "alerts" && unreadAlertCount > 0 && (
                  <span className="px-2 py-0.5 text-[11px] font-bold rounded-full bg-red-500 text-white">
                    {unreadAlertCount}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="p-4 border-t border-emerald-800/70 space-y-3">
        <div className="rounded-xl bg-emerald-900/70 p-3 text-xs space-y-1">
          <p className="font-semibold text-white truncate">{user.full_name}</p>
          <p className="text-emerald-300 truncate">{user.email}</p>
          <p className="text-[11px] uppercase tracking-wider text-emerald-400">{user.role}</p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-xl bg-emerald-800/70 hover:bg-emerald-700 text-xs font-semibold text-white cursor-pointer"
        >
          <LogOut className="h-4 w-4" /> Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#F4FAF5]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-68 shrink-0 sticky top-0 h-screen">{sidebarContent}</aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div className="w-72 h-full">{sidebarContent}</div>
          <div className="flex-1 bg-black/40" onClick={() => setMobileOpen(false)} />
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 bg-white/90 backdrop-blur border-b border-emerald-100 px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 rounded-xl border border-emerald-200 text-emerald-900 cursor-pointer"
            >
              <Menu className="h-5 w-5" />
            </button>

            {farms.length > 0 && selectedFarm && (
              <div className="flex items-center gap-2">
                <span className="text-xs font-semibold text-slate-500 hidden sm:inline">Active Farm:</span>
                <select
                  value={selectedFarm.id}
                  onChange={(e) => onSelectFarm(Number(e.target.value))}
                  className="rounded-xl border border-emerald-200 bg-emerald-50/70 px-3 py-1.5 text-sm font-semibold text-emerald-950 focus:outline-none focus:border-emerald-600"
                >
                  {farms.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name} ({f.current_crop})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-semibold border ${
                selectedFarm?.simulation_enabled
                  ? "bg-teal-50 text-teal-800 border-teal-200"
                  : "bg-emerald-50 text-emerald-800 border-emerald-200"
              }`}
            >
              <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
              {selectedFarm?.simulation_enabled ? "IoT Simulation Active" : "ESP32 Hardware Mode"}
            </span>

            <span
              className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full font-semibold border ${
                ollamaOnline
                  ? "bg-emerald-50 text-emerald-800 border-emerald-200"
                  : "bg-amber-50 text-amber-800 border-amber-200"
              }`}
            >
              <Bot className="h-3.5 w-3.5" />
              {ollamaOnline ? "Ollama LLM Online" : "Ollama Offline (Tool Mode)"}
            </span>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}
