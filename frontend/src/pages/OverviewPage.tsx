import { useMemo } from "react";
import { Database, MapPin, RefreshCw } from "lucide-react";

import { lazyChart } from "@/components/charts/lazyChart";
import { EmptyPanel } from "@/components/common/States";
import { InsightsPanel } from "@/components/dashboard/InsightsPanel";
import { KpiGrid } from "@/components/dashboard/KpiGrid";
import { useFilters } from "@/context/filter-context";
import { useDashboardData } from "@/hooks/useDashboardData";
import { buildInsights } from "@/utils/insights";
import { formatDateRange } from "@/utils/format";

// The dashboard shell and KPIs must not wait for the Recharts chunk: each
// chart loads on demand with a same-size skeleton while its chunk downloads.
const RevenueTrendChart = lazyChart(() =>
  import("@/components/charts/RevenueTrendChart").then((m) => m.RevenueTrendChart)
);
const OrdersTrendChart = lazyChart(() =>
  import("@/components/charts/OrdersTrendChart").then((m) => m.OrdersTrendChart)
);
const CityRevenueChart = lazyChart(() =>
  import("@/components/charts/CityRevenueChart").then((m) => m.CityRevenueChart)
);
const CategoryDonutChart = lazyChart(() =>
  import("@/components/charts/CategoryDonutChart").then((m) => m.CategoryDonutChart)
);
const CustomerMixChart = lazyChart(() =>
  import("@/components/charts/CustomerMixChart").then((m) => m.CustomerMixChart)
);
const RevenueProfitChart = lazyChart(() =>
  import("@/components/charts/RevenueProfitChart").then((m) => m.RevenueProfitChart)
);

export function OverviewPage() {
  const { filters, search } = useFilters();
  const {
    loading,
    errors,
    kpis,
    trend,
    cities,
    categories,
    customers,
    profitability,
    refresh,
  } = useDashboardData(filters);

  const insights = useMemo(
    () =>
      buildInsights({ kpis, cities, categories, trend, customers, profitability }),
    [kpis, cities, categories, trend, customers, profitability]
  );

  const period = kpis?.period ?? trend?.period ?? null;
  const hasError = Object.values(errors).some(Boolean);
  const selectedCity = filters.cityId
    ? cities?.cities[0]?.city ?? "Selected city"
    : null;

  const query = search.trim().toLowerCase();
  const show = (title: string) => !query || title.toLowerCase().includes(query);

  const chartFlags = {
    revenue: show("monthly revenue trend"),
    orders: show("orders trend"),
    city: show("revenue by city"),
    category: show("revenue by product category"),
    customers: show("new vs returning customers"),
    profit: show("revenue vs profit"),
  };
  const showInsights = show("business insights");
  const visibleCharts = Object.values(chartFlags).filter(Boolean).length;
  const chartGridClass = showInsights ? "xl:col-span-2" : "";

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-xl font-semibold tracking-tight text-ink-900">
              Business overview
            </h2>
            <span
              className={[
                "badge",
                hasError
                  ? "bg-amber-50 text-amber-700"
                  : loading
                    ? "bg-slate-100 text-slate-500"
                    : "bg-emerald-50 text-emerald-700",
              ].join(" ")}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              {hasError ? "Partial data" : loading ? "Refreshing" : "Live API"}
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {period
              ? formatDateRange(period.start, period.end)
              : "Loading reporting period…"}
            {" · "}
            {kpis?.order_basis ?? "Completed, non-returned orders"}
            {" · "}
            Amounts in INR
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selectedCity && (
            <span className="chip">
              <MapPin size={12} className="text-blue-600" />
              {selectedCity}
            </span>
          )}
          <span className="chip">
            <Database size={12} className="text-slate-400" />
            Synthetic demo data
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

      <section aria-label="Key performance indicators">
        <KpiGrid
          data={kpis}
          loading={loading}
          error={errors.kpis}
          search={search}
          onRetry={refresh}
        />
      </section>

      <div className={`grid grid-cols-1 gap-4 ${showInsights ? "xl:grid-cols-3" : ""}`}>
        <div className={`grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2 ${chartGridClass}`}>
          {chartFlags.revenue && (
            <RevenueTrendChart
              points={trend?.points ?? []}
              loading={loading}
              error={errors.trend}
              periodEnd={trend?.period.end}
              onRetry={refresh}
            />
          )}
          {chartFlags.orders && (
            <OrdersTrendChart
              points={trend?.points ?? []}
              loading={loading}
              error={errors.trend}
              periodEnd={trend?.period.end}
              onRetry={refresh}
            />
          )}
          {chartFlags.city && (
            <CityRevenueChart
              cities={cities?.cities ?? []}
              loading={loading}
              error={errors.cities}
              onRetry={refresh}
            />
          )}
          {chartFlags.category && (
            <CategoryDonutChart
              categories={categories?.categories ?? []}
              loading={loading}
              error={errors.categories}
              onRetry={refresh}
            />
          )}
          {chartFlags.customers && (
            <CustomerMixChart
              customers={customers}
              loading={loading}
              error={errors.customers}
              onRetry={refresh}
            />
          )}
          {chartFlags.profit && (
            <RevenueProfitChart
              months={profitability?.months ?? []}
              loading={loading}
              error={errors.profitability}
              expenseStatus={profitability?.expense_data_status}
              onRetry={refresh}
            />
          )}

          {query && visibleCharts === 0 && (
            <div className="lg:col-span-2">
              <EmptyPanel
                message={`No charts match “${search.trim()}”. Try “revenue”, “orders”, “city”, “category”, “customers” or “profit”.`}
              />
            </div>
          )}
        </div>

        {showInsights && (
          <div className="min-w-0 xl:col-span-1">
            <InsightsPanel
              insights={insights}
              loading={loading}
              error={errors.kpis ?? errors.trend}
              onRetry={refresh}
            />
          </div>
        )}
      </div>

      <p className="pb-2 text-2xs leading-relaxed text-slate-400">
        Every figure on this page is fetched from the VentureX FastAPI backend for the
        selected period and city. Metrics the backend cannot compute are shown as
        unavailable, never estimated.
      </p>
    </div>
  );
}
