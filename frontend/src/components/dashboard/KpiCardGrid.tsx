import { KpiCard } from "@/components/dashboard/KpiCard";
import type { KpiCardSpec } from "@/components/dashboard/kpi";
import { ErrorPanel, KpiSkeletonGrid } from "@/components/common/States";

export function KpiCardGrid({
  cards,
  error,
  onRetry,
}: {
  cards: KpiCardSpec[] | null;
  error?: string | null;
  onRetry: () => void;
}) {
  // A null card list is the loading state; existing cards stay visible during a
  // refresh so the page does not flash back to skeletons.
  if (error && !cards) return <ErrorPanel message={error} onRetry={onRetry} compact />;
  if (!cards) return <KpiSkeletonGrid count={8} />;

  return (
    <>
      {error && (
        <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-300">
          KPI data could not be refreshed: {error}{" "}
          <button
            type="button"
            onClick={onRetry}
            className="font-medium underline decoration-amber-400 underline-offset-2"
          >
            Retry
          </button>
        </div>
      )}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <KpiCard key={card.kpi.id} kpi={card.kpi} icon={card.icon} hint={card.hint} />
        ))}
      </div>
    </>
  );
}
