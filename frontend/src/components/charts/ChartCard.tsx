import type { ReactNode } from "react";
import { RefreshCw } from "lucide-react";
import { ErrorPanel } from "@/components/common/States";

interface ChartCardProps {
  title: string;
  subtitle?: string;
  children: ReactNode;
  footer?: ReactNode;
  className?: string;
  error?: string | null;
  loading?: boolean;
  onRetry?: () => void;
  headerExtra?: ReactNode;
}

/** Consistent chart container: header, loading note, error state and footer. */
export function ChartCard({
  title,
  subtitle,
  children,
  footer,
  className = "",
  error,
  loading,
  onRetry,
  headerExtra,
}: ChartCardProps) {
  return (
    <section
      aria-busy={loading || undefined}
      className={`card flex min-w-0 flex-col p-5 ${className}`}
    >
      <header className="mb-4 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="section-title truncate">{title}</h3>
          {subtitle && <p className="section-subtitle">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {headerExtra}
          {loading && (
            <span className="flex items-center gap-1.5 rounded-full bg-blue-50 px-2 py-1 text-2xs font-medium text-blue-700 dark:bg-blue-500/10 dark:text-blue-300">
              <RefreshCw size={11} className="animate-spin" />
              Loading
            </span>
          )}
        </div>
      </header>
      <div className="min-w-0 flex-1">
        {error && (
          <div className="mb-3">
            <ErrorPanel message={error} onRetry={onRetry} compact />
          </div>
        )}
        {children}
      </div>
      {footer && (
        <p className="mt-3 border-t border-line pt-3 text-2xs leading-relaxed text-slate-400 dark:text-slate-500">
          {footer}
        </p>
      )}
    </section>
  );
}
