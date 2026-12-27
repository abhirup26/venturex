import type { FinanceInsightsData } from "@/types/finance";
import type { LucideIcon } from "lucide-react";
import { formatINR, formatPercent } from "@/utils/format";
import { AlertTriangle, CheckCircle2, Lightbulb } from "lucide-react";

interface FinanceInsightsProps {
  data: FinanceInsightsData | null;
  error?: string | null;
  onRetry: () => void;
}

const TONE_ICON: Record<string, LucideIcon> = {
  positive: CheckCircle2,
  negative: AlertTriangle,
  warning: AlertTriangle,
  neutral: Lightbulb,
};

const TONE_COLOR: Record<string, string> = {
  positive: "text-emerald-600 bg-emerald-50 dark:bg-emerald-500/10 dark:text-emerald-400",
  negative: "text-red-600 bg-red-50 dark:bg-red-500/10 dark:text-red-400",
  warning: "text-amber-600 bg-amber-50 dark:bg-amber-500/10 dark:text-amber-400",
  neutral: "text-slate-600 bg-slate-100 dark:bg-white/[0.07] dark:text-slate-300",
};

function priorityClass(priority: string): string {
  return priority === "high"
    ? "text-red-600 bg-red-50 dark:bg-red-500/10 dark:text-red-400"
    : priority === "medium"
      ? "text-amber-600 bg-amber-50 dark:bg-amber-500/10 dark:text-amber-400"
      : "text-slate-500 bg-slate-100 dark:bg-white/[0.07] dark:text-slate-300";
}

export function FinanceInsights({ data, error, onRetry }: FinanceInsightsProps) {
  if (error && !data) {
    return (
      <div className="rounded-lg border border-red-100 bg-red-50/60 p-6 text-center dark:border-red-500/20 dark:bg-red-500/10">
        <p className="text-sm font-medium text-ink-900 dark:text-ink-50">Could not load financial insights</p>
        <p className="mt-1 text-xs leading-relaxed text-slate-600 dark:text-slate-300">{error}</p>
        <button type="button" onClick={onRetry} className="mt-3 btn-ghost">Retry</button>
      </div>
    );
  }

  if (!data) {
    return <div className="space-y-2" />;
  }

  return (
    <div className="space-y-3">
      <p className="text-2xs font-medium uppercase tracking-wide text-slate-400">
        Financial health insights
      </p>
      {data.insights.length === 0 ? (
        <div className="card p-5 text-xs text-slate-500 dark:text-slate-400">
          No financial insights could be generated for the selected filters. Insights are generated from actual
          calculations; rules that cannot be evaluated (for example, no prior period to compare) are skipped.
        </div>
      ) : (
        data.insights.map((insight) => {
          const ToneIcon = TONE_ICON[insight.tone] ?? Lightbulb;
          return (
            <article key={insight.id} className="card p-4">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className={`inline-flex items-center justify-center rounded-full ${TONE_COLOR[insight.tone] ?? TONE_COLOR.neutral} h-7 w-7 text-xs`}>
                      <ToneIcon size={13} />
                    </span>
                    <h3 className="text-sm font-semibold tracking-tight text-ink-900 dark:text-ink-50">{insight.title}</h3>
                    <span className={`inline-flex items-center h-5 px-1.5 rounded text-[10px] font-medium uppercase tracking-wide ${priorityClass(insight.priority)}`}>
                      {insight.priority}
                    </span>
                  </div>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-600 dark:text-slate-300">{insight.observation}</p>
                </div>
              </div>

              <div className="mt-3 grid grid-cols-1 gap-1.5 rounded-lg bg-slate-50/60 p-3 text-xs dark:bg-white/[0.04]">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-slate-500 dark:text-slate-400">{insight.metric.label}</span>
                  <span className="font-semibold tabular-nums text-ink-900 dark:text-ink-50">
                    {insight.metric.unit === "percent"
                      ? formatPercent(insight.metric.value)
                      : insight.metric.unit === "currency"
                        ? formatINR(insight.metric.value)
                        : String(insight.metric.value)}
                  </span>
                  {insight.metric.secondary_value !== null && (
                    <span className="text-slate-400">
                      ({insight.metric.secondary_label}:{" "}
                      {insight.metric.unit === "percent"
                        ? formatPercent(insight.metric.secondary_value)
                        : insight.metric.unit === "currency"
                          ? formatINR(insight.metric.secondary_value)
                          : String(insight.metric.secondary_value)})
                    </span>
                  )}
                </div>
              </div>

              <div className="mt-2 grid grid-cols-1 gap-2 text-xs">
                <div className="flex gap-2">
                  <span className="shrink-0 text-slate-400">Implication:</span>
                  <span className="text-slate-600 dark:text-slate-300">{insight.implication}</span>
                </div>
                <div className="flex gap-2">
                  <span className="shrink-0 text-slate-400">Action:</span>
                  <span className="text-ink-900 font-medium dark:text-ink-50">{insight.action}</span>
                </div>
              </div>
            </article>
          );
        })
      )}
      <p className="text-2xs leading-relaxed text-slate-400">{data.note}</p>
    </div>
  );
}
