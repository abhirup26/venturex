import { useState } from "react";
import { Database } from "lucide-react";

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
import { PageHeader } from "@/components/common/PageHeader";
import { useFilters } from "@/context/filter-context";
import { useRevenueData } from "@/hooks/useRevenueData";
import { errorMessage } from "@/services/api";
import { downloadRevenueCsv } from "@/services/revenue";
import { formatINR, formatNumber, formatPercent } from "@/utils/format";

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
      <PageHeader
        title="Revenue Analytics"
        description={`Revenue, order volume and growth with city, category and time-of-day intelligence. Every figure is calculated from the VentureX database for the selected filters. ${summary?.order_basis ?? "Completed, non-returned orders"}.`}
        period={period}
        loading={loading}
        errorCount={errorCount}
        onRetry={refresh}
        actions={
          <span className="chip">
            <Database size={12} className="text-slate-400" />
            Source: SQLite orders
          </span>
        }
      />

      <RevenueFilterBar exporting={exporting} onExport={handleExport} />

      {exportError && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
          Export failed: {exportError}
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
          <span className="font-medium text-ink-900 dark:text-ink-50">Revenue basis</span>
          <span className="text-slate-500 dark:text-slate-400">
            Gross sales{" "}
            <strong className="tabular-nums text-ink-900 dark:text-ink-50">
              {formatINR(basis.gross_sales)}
            </strong>
          </span>
          <span className="text-slate-500 dark:text-slate-400">
            Discounts{" "}
            <strong className="tabular-nums text-red-600 dark:text-red-400">
              −{formatINR(basis.discounts)}
            </strong>
          </span>
          <span className="text-slate-500 dark:text-slate-400">
            Net revenue{" "}
            <strong className="tabular-nums text-ink-900 dark:text-ink-50">
              {formatINR(basis.net_revenue)}
            </strong>
          </span>
          <span className="text-slate-500 dark:text-slate-400">
            Returned orders excluded{" "}
            <strong className="tabular-nums text-ink-900 dark:text-ink-50">
              {formatNumber(basis.excluded_returns.orders)}
            </strong>{" "}
            ({formatINR(basis.excluded_returns.order_value)})
          </span>
          {summary && (
            <span className="text-slate-500 dark:text-slate-400">
              Discounted orders{" "}
              <strong className="tabular-nums text-ink-900 dark:text-ink-50">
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
            <h2 className="section-title text-base">Product category revenue</h2>
            <p className="section-subtitle">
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
          <h2 className="section-title text-base">Time-based business intelligence</h2>
          <p className="section-subtitle">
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
