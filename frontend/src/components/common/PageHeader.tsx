import type { ReactNode } from "react";
import { RefreshCw } from "lucide-react";

import type { Period } from "@/types/api";
import { formatDateRange } from "@/utils/format";

interface PageHeaderProps {
  title: string;
  description: string;
  period: Period | null;
  loading: boolean;
  errorCount: number;
  onRetry: () => void;
  actions?: ReactNode;
}

/** Title block, live-data badge and partial-data banner used by the Part 7 pages. */
export function PageHeader({
  title,
  description,
  period,
  loading,
  errorCount,
  onRetry,
  actions,
}: PageHeaderProps) {
  return (
    <>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight text-ink-900 dark:text-ink-50 sm:text-2xl">
              {title}
            </h2>
            <span
              className={[
                "badge",
                errorCount > 0
                  ? "bg-amber-50 text-amber-700 dark:bg-amber-500/15 dark:text-amber-400"
                  : loading
                    ? "bg-slate-100 text-slate-500 dark:bg-white/5 dark:text-slate-400"
                    : "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-400",
              ].join(" ")}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {errorCount > 0 ? "Partial data" : loading ? "Refreshing" : "Live API"}
            </span>
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-500 dark:text-slate-400">
            {description}
          </p>
          <p data-visual-mask="period" className="mt-1 text-xs text-slate-400 dark:text-slate-500">
            {period
              ? `Reporting period: ${formatDateRange(period.start, period.end)} · `
              : loading
                ? "Loading reporting period… · "
                : ""}
            Amounts in INR
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {actions}
          <button
            type="button"
            onClick={onRetry}
            disabled={loading}
            className="btn-secondary disabled:opacity-60"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            {loading ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </div>

      {errorCount > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
          {errorCount} section{errorCount === 1 ? "" : "s"} could not be loaded. Sections
          that succeeded are still shown.{" "}
          <button
            type="button"
            onClick={onRetry}
            className="font-medium underline decoration-amber-400 underline-offset-2"
          >
            Retry
          </button>
        </div>
      )}
    </>
  );
}