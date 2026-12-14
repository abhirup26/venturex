import { ArrowRight, Target } from "lucide-react";

import { InsightSkeleton, EmptyPanel, ErrorPanel } from "@/components/common/States";
import { RECOMMENDATION_TONES, segmentColor } from "@/components/customers/customerUi";
import type { RecommendationsData } from "@/types/customers";
import { formatINR, formatNumber, formatPercent } from "@/utils/format";

interface RecommendationCardsProps {
  data: RecommendationsData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

const PRIORITY_STYLES: Record<string, string> = {
  high: "bg-red-50 text-red-700 border-red-100",
  medium: "bg-amber-50 text-amber-700 border-amber-100",
  low: "bg-slate-100 text-slate-600 border-line",
};

function metricValue(value: number, unit: string): string {
  if (unit === "currency") return formatINR(value);
  if (unit === "percent") return formatPercent(value, 1);
  return formatNumber(value);
}

export function RecommendationCards({
  data,
  loading,
  error,
  onRetry,
}: RecommendationCardsProps) {
  if (loading && !data) {
    return (
      <section className="card p-5">
        <InsightSkeleton />
      </section>
    );
  }
  if (error && !data) {
    return (
      <section className="card p-5">
        <ErrorPanel message={error} onRetry={onRetry} />
      </section>
    );
  }
  if (!data || data.recommendations.length === 0) {
    return (
      <section className="card p-5">
        <EmptyPanel message="No segment-targeted recommendations could be generated for this window." />
      </section>
    );
  }

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="section-title">Recommended actions</h3>
          <p className="section-subtitle">
            Generated from the current segment sizes and observed behaviour — no revenue uplift is
            claimed
          </p>
        </div>
        <span className="chip">
          <Target size={12} />
          {data.recommendations.length} recommendations
        </span>
      </header>

      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {data.recommendations.map((item) => (
          <article
            key={item.id}
            className={`rounded-lg border p-3.5 ${RECOMMENDATION_TONES[item.tone] ?? RECOMMENDATION_TONES.neutral}`}
          >
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className="inline-flex items-center gap-1.5 rounded-md px-1.5 py-0.5 text-2xs font-semibold text-white"
                style={{ backgroundColor: segmentColor(item.target_segment) }}
              >
                {item.target_segment}
              </span>
              <span
                className={`badge border ${PRIORITY_STYLES[item.priority] ?? PRIORITY_STYLES.low}`}
              >
                {item.priority} priority
              </span>
            </div>

            <p className="mt-2 text-sm font-medium leading-snug text-ink-900">
              {item.behaviour}
            </p>

            <div className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 rounded-md bg-white/70 px-2 py-1.5">
              <span className="text-2xs uppercase tracking-wider text-slate-400">
                {item.metric.label}
              </span>
              <span className="text-sm font-semibold tabular-nums text-ink-900">
                {metricValue(item.metric.value, item.metric.unit)}
              </span>
              {item.metric.secondary_label &&
                item.metric.secondary_value !== null &&
                item.metric.secondary_value !== undefined && (
                  <span className="text-2xs text-slate-500">
                    {item.metric.secondary_label}:{" "}
                    <strong className="tabular-nums text-ink-700">
                      {item.metric.secondary_label.toLowerCase().includes("revenue")
                        ? formatINR(item.metric.secondary_value)
                        : formatNumber(item.metric.secondary_value)}
                    </strong>
                  </span>
                )}
            </div>

            <div className="mt-2.5 space-y-1.5">
              <p className="flex items-start gap-1.5 text-xs leading-relaxed text-ink-700">
                <ArrowRight size={12} className="mt-1 shrink-0 text-slate-400" />
                <span>{item.action}</span>
              </p>
              <p className="pl-[18px] text-2xs leading-relaxed text-slate-500">
                Objective: {item.objective}
              </p>
            </div>
          </article>
        ))}
      </div>

      <p className="mt-3 border-t border-line/70 pt-2.5 text-2xs leading-relaxed text-slate-400">
        {data.note}
      </p>
    </section>
  );
}
