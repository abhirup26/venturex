import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Info,
  Lightbulb,
} from "lucide-react";

import { ErrorPanel, InsightSkeleton } from "@/components/common/States";
import type { InsightsData, RevenueInsight } from "@/types/revenue";
import { formatINR, formatNumber, formatPercent } from "@/utils/format";

interface RevenueInsightsProps {
  data: InsightsData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

function formatMetric(value: number, unit: string): string {
  if (unit === "currency") return formatINR(value);
  if (unit === "percent") return formatPercent(value, 2);
  if (unit === "percentage_points") {
    return `${value >= 0 ? "+" : ""}${value.toFixed(2)} pp`;
  }
  return formatNumber(value);
}

function ToneIcon({ tone }: { tone: RevenueInsight["tone"] }) {
  if (tone === "warning") {
    return <AlertTriangle size={15} className="text-amber-500 dark:text-amber-400" />;
  }
  if (tone === "positive") {
    return <ArrowUpRight size={15} className="text-emerald-600 dark:text-emerald-400" />;
  }
  if (tone === "negative") {
    return <ArrowDownRight size={15} className="text-red-500 dark:text-red-400" />;
  }
  return <Info size={15} className="text-blue-500 dark:text-blue-400" />;
}

const TONE_BORDER: Record<RevenueInsight["tone"], string> = {
  positive: "border-l-emerald-400",
  negative: "border-l-red-400",
  warning: "border-l-amber-400",
  neutral: "border-l-blue-300",
};

export function RevenueInsights({
  data,
  loading,
  error,
  onRetry,
}: RevenueInsightsProps) {
  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex items-start gap-2.5">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
          <Lightbulb size={16} />
        </span>
        <div>
          <h3 className="section-title">Business insights</h3>
          <p className="section-subtitle">
            Generated from the filtered calculations, with observation, supporting metric,
            interpretation and action
          </p>
        </div>
      </header>

      {loading && !data ? (
        <InsightSkeleton />
      ) : error && !data ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : !data || data.insights.length === 0 ? (
        <p className="text-sm text-slate-500 dark:text-slate-400">
          No insight rules can be evaluated for this selection. That usually means there is
          no comparable previous period and no revenue to compare.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {data.insights.map((insight) => (
            <article
              key={insight.id}
              className={[
                "rounded-lg border border-line border-l-[3px] bg-[var(--vx-surface)] p-4 dark:border-white/10",
                TONE_BORDER[insight.tone],
              ].join(" ")}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-start gap-2">
                  <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-slate-50 dark:bg-white/[0.06]">
                    <ToneIcon tone={insight.tone} />
                  </span>
                  <h4 className="text-[13px] font-semibold leading-snug text-ink-900 dark:text-ink-50">
                    {insight.title}
                  </h4>
                </div>
                <span className="badge shrink-0 bg-slate-100 text-slate-500 dark:bg-white/[0.07] dark:text-slate-400">
                  {insight.priority}
                </span>
              </div>

              <div className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5 rounded-md bg-slate-50 px-2.5 py-1.5 dark:bg-white/[0.04]">
                <span className="text-2xs uppercase tracking-wide text-slate-400">
                  {insight.metric.label}
                </span>
                <span className="text-sm font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                  {formatMetric(insight.metric.value, insight.metric.unit)}
                </span>
                {insight.metric.secondary_label !== undefined && (
                  <span className="text-2xs text-slate-400">
                    · {insight.metric.secondary_label}{" "}
                    {insight.metric.secondary_value !== null &&
                    insight.metric.secondary_value !== undefined
                      ? formatMetric(
                          insight.metric.secondary_value,
                          insight.metric.unit
                        )
                      : "—"}
                  </span>
                )}
              </div>

              <p className="mt-2 text-xs leading-relaxed text-slate-600 dark:text-slate-300">
                {insight.observation}
              </p>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                <span className="font-medium text-ink-700 dark:text-ink-200">Interpretation: </span>
                {insight.interpretation}
              </p>
              <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                <span className="font-medium text-ink-700 dark:text-ink-200">Suggested action: </span>
                {insight.action}
              </p>
            </article>
          ))}
        </div>
      )}

      {data && (
        <p className="mt-3 border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
          {data.note}
        </p>
      )}
    </section>
  );
}
