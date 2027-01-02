import type { ReactNode } from "react";
import { AlertTriangle, Inbox, RefreshCw } from "lucide-react";

export function ChartSkeleton({ height = 260 }: { height?: number }) {
  return (
    <div className="chart-skeleton flex items-end gap-2.5 px-1" style={{ height }} aria-hidden="true">
      {[38, 62, 45, 74, 56, 82, 64, 90, 58, 70].map((value, index) => (
        <div
          key={index}
          className="skeleton flex-1 rounded-t-lg"
          style={{ height: `${value}%` }}
        />
      ))}
    </div>
  );
}

export function KpiSkeletonGrid({ count = 8 }: { count?: number }) {
  return (
    <>
      {Array.from({ length: count }).map((_, index) => (
        <div key={index} className="kpi-card">
          <div className="flex items-start justify-between gap-3">
            <div className="w-full space-y-3">
              <div className="skeleton h-3 w-24" />
              <div className="skeleton h-7 w-32" />
              <div className="skeleton h-2.5 w-40" />
            </div>
            <div className="skeleton h-9 w-9 shrink-0 rounded-[10px]" />
          </div>
        </div>
      ))}
    </>
  );
}

export function ErrorPanel({
  message,
  onRetry,
  compact = false,
}: {
  message: string;
  onRetry?: () => void;
  compact?: boolean;
}) {
  return (
    <div
      role="alert"
      className={[
        "flex flex-col items-center justify-center gap-3 rounded-xl border border-red-200/80 bg-red-50/60 px-4 text-center dark:border-red-500/20 dark:bg-red-500/[0.08]",
        compact ? "py-8" : "py-12",
      ].join(" ")}
    >
      <span className="flex h-10 w-10 items-center justify-center rounded-full bg-red-100 text-red-600 dark:bg-red-500/15 dark:text-red-400">
        <AlertTriangle size={17} />
      </span>
      <div>
        <p className="text-sm font-semibold text-ink-900">Could not load this data</p>
        <p className="mx-auto mt-1 max-w-sm text-xs leading-relaxed text-slate-500 dark:text-slate-400">
          {message}
        </p>
      </div>
      {onRetry && (
        <button type="button" onClick={onRetry} className="btn-secondary mt-1">
          <RefreshCw size={14} />
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyPanel({
  message,
  icon,
  action,
}: {
  message: string;
  icon?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-xl border border-dashed border-line px-4 py-12 text-center">
      <span className="flex h-11 w-11 items-center justify-center rounded-full bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
        {icon ?? <Inbox size={18} />}
      </span>
      <p className="max-w-xs text-xs leading-relaxed text-slate-500 dark:text-slate-400">{message}</p>
      {action}
    </div>
  );
}

export function InsightSkeleton() {
  return (
    <div className="space-y-5">
      {Array.from({ length: 4 }).map((_, index) => (
        <div key={index} className="space-y-2.5">
          <div className="skeleton h-3 w-32" />
          <div className="skeleton h-2.5 w-full" />
          <div className="skeleton h-2.5 w-4/5" />
        </div>
      ))}
    </div>
  );
}
