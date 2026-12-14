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
    return <AlertTriangle size={14} className="text-amber-500" />;
  }
  if (tone === "positive") {
    return <ArrowUpRight size={14} className="text-emerald-600" />;
  }
  if (tone === "negative") {
    return <ArrowDownRight size={14} className="text-red-500" />;
  }
  return <Info size={14} className="text-blue-500" />;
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
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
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
        <p className="text-sm text-slate-500">
          No insights are available for this combination of filters.
        </p>
      ) : (
        <ul className="space-y-4">
          {insights.map((insight) => (
            <li key={insight.id} className="flex gap-2.5">
              <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-slate-50">
                <InsightIcon tone={insight.tone} />
              </span>
              <div className="min-w-0">
                <p className="text-[13px] font-semibold text-ink-900">
                  {insight.title}
                </p>
                <p className="mt-0.5 text-xs leading-relaxed text-slate-500">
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
