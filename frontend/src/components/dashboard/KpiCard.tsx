import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { useAnimatedNumber } from "@/hooks/useAnimatedNumber";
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
  /** Hide only the numeric value in visual tests when it changes with live data. */
  maskValue?: boolean;
}

function UnitLabel({ format }: { format: string }) {
  const label =
    format === "currency" ? "INR" : format === "percent" ? "Rate" : "Count";
  return <span className="text-2xs font-medium uppercase tracking-wide text-slate-400 dark:text-slate-500">{label}</span>;
}

export function KpiCard({ kpi, icon: Icon, hint, trend, maskValue = false }: KpiCardProps) {
  const numericTarget =
    kpi.available && typeof kpi.value === "number" && Number.isFinite(kpi.value)
      ? kpi.value
      : null;
  const animated = useAnimatedNumber(numericTarget);
  const value = formatKpiValue(
    animated !== null && numericTarget !== null ? { ...kpi, value: animated } : kpi
  );
  const delta = trend?.value ?? null;
  const isPositive = delta !== null && delta > 0;
  const isNegative = delta !== null && delta < 0;

  return (
    <article className="kpi-card group">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium text-slate-500 dark:text-slate-400">
            {kpi.label}
          </p>
          <p
            data-visual-mask={maskValue ? "kpi-value" : undefined}
            className={[
              "mt-2 text-[26px] font-semibold leading-none tracking-tight tabular-nums",
              kpi.available && kpi.value !== null
                ? "text-ink-900"
                : "text-slate-400 dark:text-slate-500",
            ].join(" ")}
            title={
              kpi.value !== null && kpi.format === "currency"
                ? formatINR(kpi.value)
                : undefined
            }
          >
            {value}
          </p>
          <p className="mt-2 min-h-[16px] text-2xs leading-relaxed text-slate-400 dark:text-slate-500">
            {kpi.note ?? hint}
          </p>
        </div>
        <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-[10px] bg-blue-50 text-blue-600 transition-colors group-hover:bg-blue-100 dark:bg-blue-500/[0.14] dark:text-blue-400 dark:group-hover:bg-blue-500/20">
          <Icon size={18} strokeWidth={1.9} />
        </span>
      </div>

      <div className="mt-3 flex min-h-[18px] items-center justify-between border-t border-line pt-2.5">
        {trend?.supported ? (
          <span
            className={[
              "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium tabular-nums",
              isPositive
                ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-400"
                : isNegative
                  ? "bg-red-50 text-red-700 dark:bg-red-500/10 dark:text-red-400"
                  : "bg-slate-100 text-slate-500 dark:bg-white/5 dark:text-slate-400",
            ].join(" ")}
          >
            {isPositive ? (
              <ArrowUpRight size={13} />
            ) : isNegative ? (
              <ArrowDownRight size={13} />
            ) : (
              <Minus size={13} />
            )}
            {delta === null ? "No prior data" : formatDelta(delta)}
          </span>
        ) : (
          <UnitLabel format={kpi.format} />
        )}
        {trend?.supported && delta !== null && (
          <span className="text-2xs text-slate-400 dark:text-slate-500">vs previous period</span>
        )}
      </div>
    </article>
  );
}
