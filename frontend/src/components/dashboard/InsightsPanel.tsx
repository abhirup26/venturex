import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  Info,
  Lightbulb,
} from "lucide-react";

import { ErrorPanel, InsightSkeleton } from "@/components/common/States";
import type { Insight } from "@/utils/insights";

interface InsightsPanelProps {
  insights: Insight[];
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

function InsightIcon({ tone }: { tone: Insight["tone"] }) {
  if (tone === "warning") {
    return <AlertTriangle size={14} className="text-amber-600 dark:text-amber-400" />;
  }
  if (tone === "positive") {
    return <ArrowUpRight size={14} className="text-emerald-600 dark:text-emerald-400" />;
  }
  if (tone === "negative") {
    return <ArrowDownRight size={14} className="text-red-600 dark:text-red-400" />;
  }
  return <Info size={14} className="text-blue-600 dark:text-blue-400" />;
}

function InsightToneClasses({ tone }: { tone: Insight["tone"] }) {
  switch (tone) {
    case "warning":
      return "bg-amber-50 text-amber-600 dark:bg-amber-500/15 dark:text-amber-400";
    case "positive":
      return "bg-emerald-50 text-emerald-600 dark:bg-emerald-500/15 dark:text-emerald-400";
    case "negative":
      return "bg-red-50 text-red-600 dark:bg-red-500/15 dark:text-red-400";
    default:
      return "bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400";
  }
}

export function InsightsPanel({
  insights,
  loading,
  error,
  onRetry,
}: InsightsPanelProps) {
  return (
    <section className="card flex h-full min-w-0 flex-col p-5">
      <header className="mb-4 flex items-start gap-2.5">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
          <Lightbulb size={16} />
        </span>
        <div>
          <h3 className="section-title">Business insights</h3>
          <p className="section-subtitle">
            Generated from the current API response — not hardcoded
          </p>
        </div>
      </header>

      {loading && insights.length === 0 ? (
        <InsightSkeleton />
      ) : error && insights.length === 0 ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : insights.length === 0 ? (
        <p className="text-sm leading-relaxed text-slate-500 dark:text-slate-400">
          No insights are available for this combination of filters.
        </p>
      ) : (
        <ul className="space-y-4">
          {insights.map((insight) => (
            <li
              key={insight.id}
              className="flex gap-3 rounded-lg border border-transparent p-2 transition-colors hover:border-line hover:bg-canvas dark:hover:border-white/5 dark:hover:bg-white/[0.03]"
            >
              <span
                className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-md ${InsightToneClasses({
                  tone: insight.tone,
                })}`}
              >
                <InsightIcon tone={insight.tone} />
              </span>
              <div className="min-w-0">
                <p className="text-[13px] font-semibold leading-snug text-ink-900 dark:text-ink-100">
                  {insight.title}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-slate-500 dark:text-slate-400">
                  {insight.body}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}

      <p className="mt-auto border-t border-line/70 pt-3 text-2xs leading-relaxed text-slate-400">
        Simple, transparent rules over the current figures. Unavailable metrics are
        reported as missing rather than estimated.
      </p>
    </section>
  );
}
