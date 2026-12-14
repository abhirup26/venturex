import { useState } from "react";
import { Database, RefreshCw } from "lucide-react";

import { CategoryDonutCard, CategoryBarCard, CategoryPerformanceTable, CategoryTrendChart } from "@/components/revenue/CategoryRevenueSection";
import { CityRevenueTable } from "@/components/revenue/CityRevenueTable";
import { DailyRevenueChart } from "@/components/revenue/DailyRevenueChart";
import { MonthlyRevenueChart } from "@/components/revenue/MonthlyRevenueChart";
import { RevenueFilterBar } from "@/components/revenue/RevenueFilterBar";
import { RevenueGrowthChart } from "@/components/revenue/RevenueGrowthChart";
import { RevenueInsights } from "@/components/revenue/RevenueInsights";
import { RevenueKpis } from "@/components/revenue/RevenueKpis";
import { RevenueOrdersChart } from "@/components/revenue/RevenueOrdersChart";
import { HourlyRevenueChart, WeekdayRevenueChart } from "@/components/revenue/TimeIntelligence";
import { WeeklyRevenueChart } from "@/components/revenue/WeeklyRevenueChart";
import { useFilters } from "@/context/FilterContext";
import { useRevenueData } from "@/hooks/useRevenueData";
import { errorMessage } from "@/services/api";
import { downloadRevenueCsv } from "@/services/revenue";
import { formatDateRange, formatINR, formatNumber, formatPercent } from "@/utils/format";

export function RevenuePage() {
  const { filters } = useFilters();
  const {
    loading,
    errors,
    summary,
    daily,
    weekly,
    monthly,
    growth,
    cities,
    categories,
    categoryTrend,
    weekday,
    hour,
    insights,
    refresh,
  } = useRevenueData(filters);

  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<string | null>(null);

  const period = summary?.period ?? daily?.period ?? null;
  const errorCount = Object.values(errors).filter(Boolean).length;
  const basis = summary?.revenue_basis;

  const handleExport = async () => {
    setExporting(true);
    setExportError(null);
    try {
      await downloadRevenueCsv(filters);
    } catch (error) {
      setExportError(errorMessage(error));
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight text-ink-900">
              Revenue Analytics
            </h2>
            <span
              className={[
                "badge",
                errorCount > 0
                  ? "bg-amber-50 text-amber-700"
                  : loading
                    ? "bg-slate-100 text-slate-500"
                    : "bg-emerald-50 text-emerald-700",
              ].join(" ")}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {errorCount > 0 ? "Partial data" : loading ? "Refreshing" : "Live API"}
            </span>
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-slate-500">
            Revenue, order volume and growth with city, category and time-of-day
            intelligence. Every figure is calculated from the VentureX database for the
            selected filters.
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {period ? formatDateRange(period.start, period.end) : "Loading reporting period…"}
            {" · "}
            {summary?.order_basis ?? "Completed, non-returned orders"}
            {" · "}
            Amounts in INR
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="chip">
            <Database size={12} className="text-slate-400" />
            Source: SQLite orders
          </span>
          <button
            type="button"
            onClick={refresh}
            disabled={loading}
            className="btn-ghost disabled:opacity-60"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            {loading ? "Refreshing" : "Refresh"}
          </button>
        </div>
      </div>

      <RevenueFilterBar exporting={exporting} onExport={handleExport} />

      {exportError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
          Export failed: {exportError}
        </div>
      )}
      {errorCount > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          {errorCount} revenue section{errorCount === 1 ? "" : "s"} could not be loaded.
          Figures shown come from the sections that succeeded.{" "}
          <button
            type="button"
            onClick={refresh}
            className="font-medium underline decoration-amber-400 underline-offset-2"
          >
            Retry
          </button>
        </div>
      )}

      <section aria-label="Revenue key performance indicators">
        <RevenueKpis
          summary={summary}
          loading={loading}
          error={errors.summary}
          onRetry={refresh}
        />
      </section>

      {basis && (
        <section className="card flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 text-xs">
          <span className="font-medium text-ink-900">Revenue basis</span>
          <span className="text-slate-500">
            Gross sales{" "}
            <strong className="tabular-nums text-ink-900">
              {formatINR(basis.gross_sales)}
            </strong>
          </span>
          <span className="text-slate-500">
            Discounts{" "}
            <strong className="tabular-nums text-red-600">
              −{formatINR(basis.discounts)}
            </strong>
          </span>
          <span className="text-slate-500">
            Net revenue{" "}
            <strong className="tabular-nums text-ink-900">
              {formatINR(basis.net_revenue)}
            </strong>
          </span>
          <span className="text-slate-500">
            Returned orders excluded{" "}
            <strong className="tabular-nums text-ink-900">
              {formatNumber(basis.excluded_returns.orders)}
            </strong>{" "}
            ({formatINR(basis.excluded_returns.order_value)})
          </span>
          {summary && (
            <span className="text-slate-500">
              Discounted orders{" "}
              <strong className="tabular-nums text-ink-900">
                {formatNumber(summary.discounted_orders)}
              </strong>{" "}
              ({formatPercent(summary.discounted_order_share_pct, 1)})
            </span>
          )}
          <span className="ml-auto text-2xs text-slate-400">
            Returned orders are excluded, not netted.
          </span>
        </section>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="min-w-0 lg:col-span-2">
          <DailyRevenueChart
            data={daily}
            loading={loading}
            error={errors.daily}
            onRetry={refresh}
          />
        </div>
        <WeeklyRevenueChart
          data={weekly}
          loading={loading}
          error={errors.weekly}
          onRetry={refresh}
        />
        <MonthlyRevenueChart
          data={monthly}
          growth={growth}
          loading={loading}
          error={errors.monthly}
          onRetry={refresh}
        />
        <RevenueOrdersChart
          data={monthly}
          growth={growth}
          loading={loading}
          error={errors.monthly}
          onRetry={refresh}
        />
        <RevenueGrowthChart
          data={growth}
          loading={loading}
          error={errors.growth}
          onRetry={refresh}
        />
      </div>

      <CityRevenueTable
        data={cities}
        loading={loading}
        error={errors.cities}
        onRetry={refresh}
      />

      <div className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold tracking-tight text-ink-900">
              Product category revenue
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              Contribution, comparison and monthly movement at item level
            </p>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <CategoryDonutCard
            data={categories}
            loading={loading}
            error={errors.categories}
            onRetry={refresh}
          />
          <CategoryBarCard
            data={categories}
            loading={loading}
            error={errors.categories}
            onRetry={refresh}
          />
          <CategoryTrendChart
            data={categoryTrend}
            loading={loading}
            error={errors.categoryTrend}
            onRetry={refresh}
          />
        </div>
        <CategoryPerformanceTable
          data={categories}
          loading={loading}
          error={errors.categories}
          onRetry={refresh}
        />
      </div>

      <div className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold tracking-tight text-ink-900">
            Time-based business intelligence
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Weekday, weekend and hourly demand patterns from the selected orders
          </p>
        </div>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <WeekdayRevenueChart
            data={weekday}
            loading={loading}
            error={errors.weekday}
            onRetry={refresh}
          />
          <HourlyRevenueChart
            data={hour}
            loading={loading}
            error={errors.hour}
            onRetry={refresh}
          />
        </div>
      </div>

      <RevenueInsights
        data={insights}
        loading={loading}
        error={errors.insights}
        onRetry={refresh}
      />

      <p className="pb-2 text-2xs leading-relaxed text-slate-400">
        Revenue = SUM(orders.order_value) for completed, non-returned orders, where
        order_value is the post-discount amount charged. Category figures use item-level
        line values and are not added to order-level revenue. Growth is null when the
        comparison period has zero or missing revenue. Cost metrics are only shown where
        the database records a cost; unknown costs are never treated as zero.
      </p>
    </div>
  );
}
