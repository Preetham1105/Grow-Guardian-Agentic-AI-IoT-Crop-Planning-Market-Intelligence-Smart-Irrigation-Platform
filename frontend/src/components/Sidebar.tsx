import React from "react";
import {
  Activity,
  Bell,
  Bot,
  ChevronLeft,
  ChevronRight,
  CloudSun,
  Droplets,
  FileText,
  Gauge,
  Layers,
  LayoutDashboard,
  Leaf,
  Settings,
  Sprout,
  Store,
  TrendingUp,
  UserCheck,
  X,
} from "lucide-react";
import type { ConnectivityStatus, NavPageId } from "../types/growGuardian";

export interface NavItemConfig {
  id: NavPageId;
  label: string;
  section: "Overview" | "Market Intelligence" | "Advisory & Ops";
  icon: React.ComponentType<{ className?: string }>;
}

export const NAV_ITEMS: NavItemConfig[] = [
  { id: "dashboard", label: "Dashboard", section: "Overview", icon: LayoutDashboard },
  { id: "environment", label: "Environment", section: "Overview", icon: Activity },
  { id: "irrigation", label: "Smart Irrigation", section: "Overview", icon: Droplets },
  { id: "weather", label: "Weather", section: "Overview", icon: CloudSun },
  { id: "market", label: "Market Prices", section: "Market Intelligence", icon: Store },
  { id: "analytics", label: "Price Analytics", section: "Market Intelligence", icon: TrendingUp },
  { id: "advisor", label: "AI Crop Advisor", section: "Market Intelligence", icon: Sprout },
  { id: "growth", label: "Plant Growth", section: "Market Intelligence", icon: Layers },
  { id: "assistant", label: "AI Assistant", section: "Advisory & Ops", icon: Bot },
  { id: "optimization", label: "Resource Optimization", section: "Advisory & Ops", icon: Gauge },
  { id: "alerts", label: "Alerts", section: "Advisory & Ops", icon: Bell },
  { id: "reports", label: "Reports", section: "Advisory & Ops", icon: FileText },
  { id: "settings", label: "Settings", section: "Advisory & Ops", icon: Settings },
];

interface SidebarProps {
  activePage: NavPageId;
  onSelectPage: (page: NavPageId) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  connectivity: ConnectivityStatus;
  unreadAlerts: number;
  farmerName: string;
  farmName: string;
  storageMode: string;
}

export default function Sidebar({
  activePage,
  onSelectPage,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  connectivity,
  unreadAlerts,
  farmerName,
  farmName,
  storageMode,
}: SidebarProps) {
  const sections: Array<NavItemConfig["section"]> = [
    "Overview",
    "Market Intelligence",
    "Advisory & Ops",
  ];

  const isOnline = connectivity.status === "online";

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-[#0B3022]/55 backdrop-blur-xs lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 flex flex-col bg-[#0C3325] text-white transition-all duration-300 ease-out lg:static lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        } ${collapsed ? "lg:w-20" : "lg:w-[285px]"} w-[285px] border-r border-[#174835]`}
        aria-label="Grow Guardian Sidebar Navigation"
      >
        {/* Brand Header */}
        <div className="flex h-16 shrink-0 items-center justify-between border-b border-white/10 px-4">
          <div className="flex items-center gap-3 overflow-hidden">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#A6D65A] text-[#0B3022] shadow-xs">
              <Leaf className="h-5 w-5" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <span className="block truncate text-base font-extrabold tracking-tight text-white">
                  Grow Guardian
                </span>
                <span className="block truncate text-[11px] font-medium text-[#A6D65A]">
                  Agri Intelligence SaaS
                </span>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-emerald-200 hover:bg-white/10 hover:text-white lg:hidden"
            aria-label="Close navigation drawer"
          >
            <X className="h-5 w-5" />
          </button>

          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden h-7 w-7 items-center justify-center rounded-lg border border-white/15 bg-white/5 text-emerald-100 transition-colors hover:bg-white/15 lg:flex"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
          </button>
        </div>

        {/* System Connection Status Strip */}
        {!collapsed && (
          <div className="mx-3 mt-3 rounded-xl border border-white/10 bg-[#0B3022] px-3 py-2.5">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="flex items-center gap-2 font-semibold text-emerald-100">
                <span
                  className={`h-2 w-2 rounded-full ${
                    isOnline ? "bg-[#A6D65A] animate-pulse" : "bg-amber-400"
                  }`}
                />
                {connectivity.label || "Standby"}
              </span>
              <span className="rounded-md bg-white/10 px-1.5 py-0.5 font-mono text-[10px] text-emerald-200">
                ESP32
              </span>
            </div>
          </div>
        )}

        {/* Navigation Menu */}
        <nav className="flex-1 overflow-y-auto px-3 py-3 space-y-4">
          {sections.map((section) => (
            <div key={section} className="space-y-1">
              {!collapsed && (
                <p className="px-3 pb-1 text-[10px] font-semibold tracking-wider text-emerald-300/65 uppercase">
                  {section}
                </p>
              )}
              {NAV_ITEMS.filter((item) => item.section === section).map((item) => {
                const Icon = item.icon;
                const active = activePage === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => {
                      onSelectPage(item.id);
                      onCloseMobile();
                    }}
                    title={collapsed ? item.label : undefined}
                    className={`group flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-sm transition-all duration-150 ${
                      active
                        ? "bg-[#276B4E] font-semibold text-white shadow-xs"
                        : "font-medium text-emerald-100/80 hover:bg-white/10 hover:text-white"
                    } ${collapsed ? "lg:justify-center lg:px-2" : ""}`}
                  >
                    <span className="flex items-center gap-3 min-w-0">
                      <Icon
                        className={`h-4 w-4 shrink-0 ${
                          active ? "text-[#A6D65A]" : "text-emerald-300/75 group-hover:text-white"
                        }`}
                      />
                      {!collapsed && <span className="truncate">{item.label}</span>}
                    </span>

                    {!collapsed && item.id === "alerts" && unreadAlerts > 0 && (
                      <span className="rounded-full bg-[#EF4444] px-2 py-0.5 text-[10px] font-bold text-white tabular-nums">
                        {unreadAlerts}
                      </span>
                    )}
                  </button>
                );
              })}
            </div>
          ))}
        </nav>

        {/* Farmer Profile Footer */}
        <div className="shrink-0 border-t border-white/10 p-3">
          <div
            className={`flex items-center gap-3 rounded-xl bg-[#0B3022] p-2.5 ${
              collapsed ? "lg:justify-center" : ""
            }`}
          >
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#276B4E] text-[#A6D65A]">
              <UserCheck className="h-4 w-4" />
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <p className="truncate text-xs font-bold text-white">{farmerName}</p>
                <p className="truncate text-[11px] text-emerald-200/75">{farmName}</p>
                <span className="mt-1 inline-block rounded bg-white/10 px-1.5 py-0.5 text-[9px] font-semibold tracking-wide text-[#A6D65A] uppercase">
                  {storageMode === "firebase_and_sqlite" ? "Firebase + SQLite" : "Local SQLite"}
                </span>
              </div>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
