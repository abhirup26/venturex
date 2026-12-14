import {
  IndianRupee,
  PiggyBank,
  Percent,
  ReceiptText,
  Repeat2,
  ShoppingCart,
  TrendingUp,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import { KpiCard } from "@/components/dashboard/KpiCard";
import type { KpiTrend } from "@/components/dashboard/KpiCard";
import { EmptyPanel, ErrorPanel, KpiSkeletonGrid } from "@/components/common/States";
import type { KpisData } from "@/types/api";
import { pctChange } from "@/utils/format";

const KPI_ORDER = [
  "total_revenue",
  "total_orders",
  "avg_order_value",
  "gross_profit",
  "contribution_margin",
  "active_customers",
  "retention_rate",
  "revenue_growth",
];

const KPI_META: Record<string, { icon: LucideIcon; hint: string; label?: string }> = {
  total_revenue: {
    icon: IndianRupee,
    label: "Total revenue",
    hint: "Completed, non-returned orders; post-discount order value.",
  },
  total_orders: {
    icon: ShoppingCart,
    label: "Total orders",
    hint: "Orders with status completed and no return flag.",
  },
  avg_order_value: {
    icon: ReceiptText,
    hint: "Net revenue divided by completed orders.",
  },
  gross_profit: {
    icon: PiggyBank,
    hint: "Net revenue minus cost of goods sold.",
  },
  contribution_margin: {
    icon: Percent,
    hint: "Gross profit minus delivery cost, as a share of revenue.",
  },
  active_customers: {
    icon: Users,
    hint: "Customers with at least one completed order in the window.",
  },
  retention_rate: {
    icon: Repeat2,
    hint: "Customers active in both periods divided by the previous period.",
  },
  revenue_growth: {
    icon: TrendingUp,
    hint: "Current window revenue versus the previous equal-length window.",
  },
};

interface KpiGridProps {
  data: KpisData | null;
  loading: boolean;
  error?: string | null;
  search: string;
  onRetry: () => void;
}

const COMPARED_KPIS = ["total_revenue", "total_orders", "avg_order_value"];

function trendFor(id: string, data: KpisData | null): KpiTrend | undefined {
  if (!COMPARED_KPIS.includes(id)) {
    return undefined;
  }

  const comparison = data?.comparison;
  if (!comparison) {
    return { value: null, supported: true };
  }

  // A "window_halves" comparison measures the second half of the period, not the
  // whole-period totals these cards show, so no delta is attached to them.
  if (comparison.basis === "window_halves") {
    return undefined;
  }

  const byId = new Map(data.kpis.map((kpi) => [kpi.id, kpi]));
  const current = byId.get(id)?.value ?? null;
  const previousAov =
    comparison.previous_orders > 0
      ? comparison.previous_revenue / comparison.previous_orders
      : null;

  if (id === "total_revenue") {
    return { value: comparison.revenue_growth_pct, supported: true };
  }
  if (id === "total_orders") {
    return { value: pctChange(current, comparison.previous_orders), supported: true };
  }
  return { value: pctChange(current, previousAov), supported: true };
}

export function KpiGrid({
  data,
  loading,
  error,
  search,
  onRetry,
}: KpiGridProps) {
  if (error && !data) {
    return <ErrorPanel message={error} onRetry={onRetry} compact />;
  }

  if (loading && !data) {
    return <KpiSkeletonGrid />;
  }

  if (!data) {
    return <KpiSkeletonGrid />;
  }

  const byId = new Map(data.kpis.map((kpi) => [kpi.id, kpi]));
  const cards = KPI_ORDER.map((id) => byId.get(id)).filter(
    (kpi): kpi is NonNullable<typeof kpi> => Boolean(kpi)
  );

  const query = search.trim().toLowerCase();
  const filtered = query
    ? cards.filter(
        (kpi) =>
          kpi.label.toLowerCase().includes(query) ||
          kpi.id.replace(/_/g, " ").includes(query)
      )
    : cards;

  if (filtered.length === 0) {
    return (
      <EmptyPanel
        message={`No KPI cards match “${search.trim()}”. Clear the search to see all metrics.`}
      />
    );
  }

  return (
    <>
      {error && (
        <div className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          <span>Some KPI data could not be refreshed: {error}</span>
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
        {filtered.map((kpi) => {
          const meta = KPI_META[kpi.id] ?? {
            icon: Percent,
            hint: kpi.note ?? "",
          };
          return (
            <KpiCard
              key={kpi.id}
              kpi={meta.label ? { ...kpi, label: meta.label } : kpi}
              icon={meta.icon}
              hint={meta.hint}
              trend={trendFor(kpi.id, data)}
            />
          );
        })}
      </div>
    </>
  );
}
