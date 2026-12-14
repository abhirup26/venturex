import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { Kpi } from "@/types/api";
import { formatDelta, formatINR, formatKpiValue } from "@/utils/format";

export interface KpiTrend {
  value: number | null;
  supported: boolean;
}

interface KpiCardProps {
  kpi: Kpi;
  icon: LucideIcon;
  hint: string;
  trend?: KpiTrend;
}

function UnitLabel({ format }: { format: string }) {
  const label =
    format === "currency" ? "INR" : format === "percent" ? "Rate" : "Count";
  return <span className="text-2xs text-slate-400">{label}</span>;
}

export function KpiCard({ kpi, icon: Icon, hint, trend }: KpiCardProps) {
  const value = formatKpiValue(kpi);
  const delta = trend?.value ?? null;
  const isPositive = delta !== null && delta > 0;
  const isNegative = delta !== null && delta < 0;

  return (
    <article className="kpi-card hover:border-slate-300">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium text-slate-500">{kpi.label}</p>
          <p
            className={[
              "mt-1.5 text-[26px] font-semibold leading-none tracking-tight tabular-nums",
              kpi.available && kpi.value !== null
                ? "text-ink-900"
                : "text-slate-400",
            ].join(" ")}
            title={
              kpi.value !== null && kpi.format === "currency"
                ? formatINR(kpi.value)
                : undefined
            }
          >
            {value}
          </p>
          <p className="mt-2 text-2xs leading-relaxed text-slate-400">
            {kpi.note ?? hint}
          </p>
        </div>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
          <Icon size={17} strokeWidth={1.9} />
        </span>
      </div>

      <div className="mt-3 flex min-h-[18px] items-center justify-between border-t border-line/70 pt-2.5">
        {trend?.supported ? (
          <span
            className={[
              "inline-flex items-center gap-1 text-xs font-medium",
              isPositive
                ? "text-emerald-600"
                : isNegative
                  ? "text-red-600"
                  : "text-slate-400",
            ].join(" ")}
          >
            {isPositive ? (
              <ArrowUpRight size={13} />
            ) : isNegative ? (
              <ArrowDownRight size={13} />
            ) : (
              <Minus size={13} />
            )}
            {delta === null ? "No prior-period data" : formatDelta(delta)}
          </span>
        ) : (
          <UnitLabel format={kpi.format} />
        )}
        {trend?.supported && delta !== null && (
          <span className="text-2xs text-slate-400">vs previous period</span>
        )}
      </div>
    </article>
  );
}
