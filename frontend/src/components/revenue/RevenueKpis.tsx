import type { LucideIcon } from "lucide-react";
import {
  ArrowDownRight,
  ArrowUpRight,
  CalendarDays,
  IndianRupee,
  MapPin,
  Minus,
  ReceiptText,
  ShoppingCart,
  Tags,
  TrendingUp,
  Users,
} from "lucide-react";

import { ErrorPanel, KpiSkeletonGrid } from "@/components/common/States";
import type { RevenueSummary } from "@/types/revenue";
import {
  formatDelta,
  formatINR,
  formatINRShort,
  formatMonth,
  formatNumber,
  formatPercent,
  pctChange,
} from "@/utils/format";

interface CardProps {
  label: string;
  value: string;
  hint: string;
  icon: LucideIcon;
  trend?: number | null;
  trendLabel?: string;
  footerLabel?: string;
  tone?: "default" | "positive" | "warning";
}

function RevenueKpiCard({
  label,
  value,
  hint,
  icon: Icon,
  trend,
  trendLabel = "vs previous period",
  footerLabel = "INR",
  tone = "default",
}: CardProps) {
  const up = trend !== undefined && trend !== null && trend > 0;
  const down = trend !== undefined && trend !== null && trend < 0;

  return (
    <article className="kpi-card">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium text-slate-500 dark:text-slate-400">{label}</p>
          <p
            className={[
              "mt-1.5 truncate text-[24px] font-semibold leading-none tracking-tight tabular-nums",
              tone === "warning" ? "text-amber-600 dark:text-amber-400" : "text-ink-900 dark:text-ink-50",
            ].join(" ")}
            title={value}
          >
            {value}
          </p>
          <p className="mt-2 line-clamp-2 text-2xs leading-relaxed text-slate-400">
            {hint}
          </p>
        </div>
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 dark:bg-blue-500/15 dark:text-blue-400">
          <Icon size={17} strokeWidth={1.9} />
        </span>
      </div>

      <div className="mt-3 flex min-h-[18px] items-center justify-between gap-2 border-t border-line/70 pt-2.5">
        {trend !== undefined ? (
          <span
            className={[
              "inline-flex items-center gap-1 text-xs font-medium",
              up
                ? "text-emerald-600 dark:text-emerald-400"
                : down
                  ? "text-red-600 dark:text-red-400"
                  : "text-slate-400",
            ].join(" ")}
          >
            {up ? (
              <ArrowUpRight size={13} />
            ) : down ? (
              <ArrowDownRight size={13} />
            ) : (
              <Minus size={13} />
            )}
            {trend === null ? "No prior-period data" : formatDelta(trend)}
          </span>
        ) : (
          <span className="text-2xs text-slate-400">{footerLabel}</span>
        )}
        {trend !== undefined && trend !== null && (
          <span className="shrink-0 text-2xs text-slate-400">{trendLabel}</span>
        )}
      </div>
    </article>
  );
}

interface RevenueKpisProps {
  summary: RevenueSummary | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}

export function RevenueKpis({
  summary,
  loading,
  error,
  onRetry,
}: RevenueKpisProps) {
  if (error && !summary) {
    return <ErrorPanel message={error} onRetry={onRetry} compact />;
  }
  if (loading && !summary) {
    return <KpiSkeletonGrid />;
  }
  if (!summary) {
    return <KpiSkeletonGrid />;
  }

  const previous = summary.previous_period;
  const growth = summary.revenue_growth_pct;
  // With no earlier window the API compares the two halves of the period, so the
  // whole-window totals on these cards get no delta.
  const halves = summary.comparison_basis === "window_halves";
  const month = summary.highest_revenue_month;
  const category = summary.highest_revenue_category;

  const cards: CardProps[] = [
    {
      label: "Total revenue",
      value: formatINRShort(summary.total_revenue),
      hint: `${formatINR(summary.total_revenue)} net of discounts · ${formatNumber(
        summary.total_orders
      )} completed orders`,
      icon: IndianRupee,
      trend: halves ? undefined : growth,
      trendLabel: "vs previous period",
    },
    {
      label: "Completed orders",
      value: formatNumber(summary.total_orders),
      hint: "Orders with status completed and no return flag.",
      icon: ShoppingCart,
      trend: halves ? undefined : pctChange(summary.total_orders, previous.orders),
    },
    {
      label: "Average order value",
      value: formatINR(summary.avg_order_value),
      hint: "Net revenue divided by completed orders.",
      icon: ReceiptText,
      trend: halves
        ? undefined
        : pctChange(summary.avg_order_value, previous.avg_order_value),
    },
    {
      label: "Revenue growth",
      value:
        growth === null ? "Unavailable" : `${growth >= 0 ? "+" : ""}${growth.toFixed(2)}%`,
      hint:
        growth === null
          ? "No comparable period has completed revenue, so growth is not estimated."
          : summary.comparison_note ??
            "Growth compares the selected window with the equal-length window before it.",
      icon: TrendingUp,
      trend: undefined,
      footerLabel:
        growth === null
          ? "Needs a comparable period"
          : halves
            ? "vs first half of the period"
            : "vs previous period",
      tone: growth === null ? "warning" : "default",
    },
    {
      label: "Revenue per customer",
      value: formatINR(summary.revenue_per_customer),
      hint: `${formatNumber(summary.unique_customers)} distinct ${
        summary.unique_customers === 1 ? "customer" : "customers"
      } with a completed order.`,
      icon: Users,
      trend: halves
        ? undefined
        : pctChange(summary.revenue_per_customer, previous.revenue_per_customer),
    },
    {
      label: "Revenue per city",
      value: formatINR(summary.revenue_per_city),
      hint: `${formatNumber(summary.active_cities)} ${
        summary.active_cities === 1 ? "city" : "cities"
      } with completed revenue.`,
      icon: MapPin,
      trend: halves
        ? undefined
        : pctChange(summary.revenue_per_city, previous.revenue_per_city),
    },
    {
      label: "Highest revenue month",
      value: month ? formatMonth(month.month) : "—",
      hint: month
        ? `${formatINRShort(month.revenue)} · ${formatMonth(month.month)}`
        : "No revenue in the selected period.",
      icon: CalendarDays,
    },
    {
      label: "Highest revenue category",
      value: category?.category ?? "—",
      hint: category
        ? `${formatINRShort(category.revenue)} item-level revenue · ${formatPercent(
            summary.gross_margin_pct
          )} overall gross margin`
        : "No category revenue in the selected period.",
      icon: Tags,
    },
  ];

  return (
    <>
      {error && (
        <div className="mb-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
          Some revenue data could not be refreshed: {error}
        </div>
      )}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((card) => (
          <RevenueKpiCard key={card.label} {...card} />
        ))}
      </div>
    </>
  );
}
