import type { ReactNode } from "react";

interface StatCardProps {
  title: string;
  value: string | number;
  unit?: string;
  subtitle?: string;
  icon: ReactNode;
  badge?: "Measured" | "Simulated" | "Estimated" | "Live";
  tone?: "green" | "amber" | "red" | "blue";
}

const TONE_MAP = {
  green: "bg-emerald-50 text-emerald-700 border-emerald-200",
  amber: "bg-amber-50 text-amber-700 border-amber-200",
  red: "bg-red-50 text-red-700 border-red-200",
  blue: "bg-sky-50 text-sky-700 border-sky-200",
};

const BADGE_STYLE = {
  Measured: "bg-emerald-100 text-emerald-800 border-emerald-200",
  Live: "bg-emerald-100 text-emerald-800 border-emerald-200",
  Simulated: "bg-teal-100 text-teal-800 border-teal-200",
  Estimated: "bg-amber-100 text-amber-800 border-amber-200",
};

export function StatCard({
  title,
  value,
  unit,
  subtitle,
  icon,
  badge,
  tone = "green",
}: StatCardProps) {
  return (
    <div className="agri-card p-4 flex flex-col justify-between gap-3 transition-shadow hover:shadow-md">
      <div className="flex items-start justify-between gap-2">
        <div className={`p-2.5 rounded-xl border ${TONE_MAP[tone]}`}>{icon}</div>
        {badge && (
          <span
            className={`text-[11px] font-semibold px-2 py-0.5 rounded-full border ${BADGE_STYLE[badge]}`}
          >
            {badge}
          </span>
        )}
      </div>
      <div>
        <p className="text-xs font-medium text-slate-500 uppercase tracking-wide">{title}</p>
        <div className="mt-1 flex items-baseline gap-1.5">
          <span className="text-2xl font-bold text-slate-900 tabular-nums">{value}</span>
          {unit && <span className="text-sm font-medium text-slate-500">{unit}</span>}
        </div>
        {subtitle && <p className="mt-1 text-xs text-slate-600">{subtitle}</p>}
      </div>
    </div>
  );
}
