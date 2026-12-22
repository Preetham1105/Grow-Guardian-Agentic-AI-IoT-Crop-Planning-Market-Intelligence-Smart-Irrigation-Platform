import React from "react";
import {
  Bell,
  ChevronRight,
  Cpu,
  Globe,
  Leaf,
  MapPin,
  Menu,
  Moon,
  RefreshCw,
  Settings,
  Sprout,
  Sun,
  User,
} from "lucide-react";
import { NAV_ITEMS } from "./Sidebar";
import type { ConnectivityStatus, LanguageCode, NavPageId } from "../types/growGuardian";

const CROP_OPTIONS = [
  "Tomato",
  "Onion",
  "Potato",
  "Beans",
  "Cabbage",
  "Cauliflower",
  "Carrot",
  "Brinjal",
  "Green Chilli",
  "Capsicum",
  "Ladies Finger",
  "Cucumbar(Kheera)",
  "Ragi(Finger Millet)",
];

const LANGUAGES: Array<{ code: LanguageCode; label: string }> = [
  { code: "en", label: "English" },
  { code: "kn", label: "ಕನ್ನಡ" },
  { code: "hi", label: "हिन्दी" },
  { code: "ta", label: "தமிழ்" },
  { code: "te", label: "తెలుగు" },
  { code: "ml", label: "മലയാളം" },
];

interface TopBarProps {
  activePage: NavPageId;
  onSelectPage: (page: NavPageId) => void;
  onOpenMobileMenu: () => void;
  backendOnline: boolean;
  connectivity?: ConnectivityStatus;
  farmLocation?: string;
  farmerName?: string;
  simulationMode?: boolean;
  darkMode?: boolean;
  onToggleDarkMode?: () => void;
  selectedCrop: string;
  onChangeSelectedCrop: (crop: string) => void;
  unreadAlerts: number;
  language: LanguageCode;
  onChangeLanguage: (lang: LanguageCode) => void;
  onRefresh: () => void;
  isRefreshing: boolean;
}

export default function TopBar({
  activePage,
  onSelectPage,
  onOpenMobileMenu,
  backendOnline,
  connectivity,
  farmLocation = "Mandya, Karnataka",
  farmerName = "Ramesh Kumar",
  simulationMode = false,
  darkMode = false,
  onToggleDarkMode,
  selectedCrop,
  onChangeSelectedCrop,
  unreadAlerts,
  language,
  onChangeLanguage,
  onRefresh,
  isRefreshing,
}: TopBarProps) {
  const currentMeta = NAV_ITEMS.find((n) => n.id === activePage) || NAV_ITEMS[0];
  const headerTitle =
    activePage === "dashboard" ? "Farm Overview & Intelligence Center" : currentMeta.label;
  const espOnline = connectivity?.status === "online";

  return (
    <header className="sticky top-0 z-30 border-b border-[#E9E8DC] bg-white px-4 py-3 sm:px-6">
      <div className="mx-auto flex max-w-[1520px] flex-wrap items-center justify-between gap-3">
        {/* Left: Hamburger + Brand Mark + Breadcrumb + Current Page Title */}
        <div className="flex items-center gap-3">
          <button
            type="button"
            onClick={onOpenMobileMenu}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] text-[#17251D] hover:bg-[#EAF3EC] lg:hidden"
            aria-label="Open menu"
          >
            <Menu className="h-5 w-5" />
          </button>

          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0B3022] text-[#A6D65A] lg:hidden">
            <Leaf className="h-4 w-4" />
          </div>

          <div>
            <nav
              aria-label="Breadcrumb"
              className="flex items-center gap-1.5 text-[11px] font-medium text-[#77857B]"
            >
              <span>Grow Guardian</span>
              <ChevronRight className="h-3 w-3" />
              <span>{currentMeta.section}</span>
              <ChevronRight className="h-3 w-3" />
              <span className="font-semibold text-[#276B4E]">{currentMeta.label}</span>
            </nav>
            <h1 className="text-base font-extrabold text-[#17251D] sm:text-lg">{headerTitle}</h1>
          </div>
        </div>

        {/* Right: System Status + ESP32 Status + Location + Crop + Theme + Notifications + Profile */}
        <div className="flex flex-wrap items-center gap-2">
          <span
            className={`gg-badge border ${
              backendOnline
                ? "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
                : "border-red-200 bg-red-50 text-red-700"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                backendOnline ? "bg-[#276B4E]" : "bg-[#EF4444]"
              }`}
            />
            {backendOnline ? "System Online" : "System Offline"}
          </span>

          <span
            className={`gg-badge hidden border sm:inline-flex ${
              simulationMode
                ? "border-blue-200 bg-blue-50 text-blue-800"
                : espOnline
                  ? "border-[#cce2cf] bg-[#EAF3EC] text-[#0B3022]"
                  : "border-amber-200 bg-amber-50 text-amber-800"
            }`}
          >
            <Cpu className="h-3 w-3" />
            {simulationMode
              ? "Simulation Mode"
              : espOnline
                ? "ESP32 Connected"
                : "ESP32 Standby"}
          </span>

          <span className="gg-badge hidden border border-[#E9E8DC] bg-[#F7F8F5] text-[#17251D] md:inline-flex">
            <MapPin className="h-3 w-3 text-[#276B4E]" />
            {farmLocation}
          </span>

          {/* Active Farm Crop Selector */}
          <label className="hidden items-center gap-1.5 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 text-xs xl:flex">
            <Sprout className="h-3.5 w-3.5 text-[#276B4E]" />
            <span className="font-medium text-[#77857B]">Crop:</span>
            <select
              value={selectedCrop}
              onChange={(e) => onChangeSelectedCrop(e.target.value)}
              aria-label="Selected farm crop"
              className="bg-transparent font-semibold text-[#17251D] outline-none"
            >
              {CROP_OPTIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </label>

          {/* Language Selector */}
          <label className="flex items-center gap-1.5 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 text-xs">
            <Globe className="h-3.5 w-3.5 text-[#276B4E]" />
            <select
              value={language}
              onChange={(e) => onChangeLanguage(e.target.value as LanguageCode)}
              aria-label="Assistant language"
              className="bg-transparent font-semibold text-[#17251D] outline-none"
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.label}
                </option>
              ))}
            </select>
          </label>

          {/* Theme Mode Toggle */}
          {onToggleDarkMode && (
            <button
              type="button"
              onClick={onToggleDarkMode}
              className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#E9E8DC] bg-white text-[#17251D] transition-colors hover:bg-[#EAF3EC]"
              title={darkMode ? "Switch to Light Mode" : "Switch to Dark Mode"}
              aria-label="Toggle color mode"
            >
              {darkMode ? <Sun className="h-4 w-4 text-amber-500" /> : <Moon className="h-4 w-4" />}
            </button>
          )}

          {/* Notification Bell */}
          <button
            type="button"
            onClick={() => onSelectPage("alerts")}
            className="relative inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#E9E8DC] bg-white text-[#17251D] transition-colors hover:bg-[#EAF3EC]"
            title="View Alerts"
            aria-label="Alerts"
          >
            <Bell className="h-4 w-4" />
            {unreadAlerts > 0 && (
              <span className="absolute -top-1 -right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#EF4444] px-1 text-[10px] font-bold text-white">
                {unreadAlerts}
              </span>
            )}
          </button>

          {/* Refresh */}
          <button
            type="button"
            onClick={onRefresh}
            className="inline-flex h-9 w-9 items-center justify-center rounded-xl border border-[#E9E8DC] bg-white text-[#17251D] transition-colors hover:bg-[#EAF3EC]"
            title="Refresh Data"
            aria-label="Refresh Data"
          >
            <RefreshCw className={`h-4 w-4 ${isRefreshing ? "animate-spin text-[#276B4E]" : ""}`} />
          </button>

          {/* User Profile Pill */}
          <button
            type="button"
            onClick={() => onSelectPage("settings")}
            className="hidden items-center gap-2 rounded-xl border border-[#E9E8DC] bg-[#F7F8F5] px-2.5 py-1.5 text-xs font-semibold text-[#17251D] hover:bg-[#EAF3EC] sm:flex"
            title="Farmer Profile & Settings"
          >
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-[#0B3022] text-white">
              <User className="h-3 w-3" />
            </span>
            <span className="max-w-[110px] truncate">{farmerName}</span>
            <Settings className="h-3.5 w-3.5 text-[#77857B]" />
          </button>
        </div>
      </div>
    </header>
  );
}
