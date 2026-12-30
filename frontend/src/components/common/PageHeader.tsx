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

/** Shared page title block: status badge, reporting period, actions and retry. */
export function PageHeader({
  title,
  description,
  period,
  loading,
  errorCount,
  onRetry,
  actions,
}: PageHeaderProps) {
  const tone =
    errorCount > 0 ? "badge-warning" : loading ? "badge-neutral" : "badge-success";

  return (
    <>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h2 className="page-title">{title}</h2>
            <span className={`badge ${tone}`}>
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {errorCount > 0 ? "Partial data" : loading ? "Refreshing" : "Live API"}
            </span>
          </div>
          <p className="mt-1.5 max-w-3xl text-[13px] leading-relaxed text-slate-500 dark:text-slate-400">
            {description}
          </p>
          <p data-visual-mask="period" className="mt-1.5 text-xs text-slate-400 dark:text-slate-500">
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
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl border border-amber-200 bg-amber-50/80 px-3.5 py-2.5 text-xs text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300">
          <span>
            {errorCount} section{errorCount === 1 ? "" : "s"} could not be loaded. Sections
            that succeeded are still shown.
          </span>
          <button
            type="button"
            onClick={onRetry}
            className="font-semibold underline decoration-amber-400 underline-offset-2"
          >
            Retry
          </button>
        </div>
      )}
    </>
  );
}
