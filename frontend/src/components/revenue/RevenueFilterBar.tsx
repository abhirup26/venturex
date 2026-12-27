import { CalendarRange, Download, Loader2, RotateCcw } from "lucide-react";

import { useFilters } from "@/context/filter-context";
import { useCategories } from "@/hooks/useCategories";
import { useCities } from "@/hooks/useCities";

interface RevenueFilterBarProps {
  exporting: boolean;
  onExport: () => void;
}

export function RevenueFilterBar({
  exporting,
  onExport,
}: RevenueFilterBarProps) {
  const { filters, setFilter, clearFilters, hasActiveFilters } = useFilters();
  const { cities, loading: citiesLoading, error: citiesError } = useCities();
  const { categories, loading: categoriesLoading, error: categoriesError } =
    useCategories();

  const handleStart = (value: string) => {
    setFilter("startDate", value);
    if (value && filters.endDate && value > filters.endDate) {
      setFilter("endDate", value);
    }
  };

  const handleEnd = (value: string) => {
    setFilter("endDate", value);
    if (value && filters.startDate && value < filters.startDate) {
      setFilter("startDate", value);
    }
  };

  return (
    <section className="card p-3" aria-label="Revenue filters">
      <div className="flex flex-wrap items-center gap-2">
        <span className="hidden items-center gap-1.5 pr-1 text-slate-500 dark:text-slate-400 sm:flex">
          <CalendarRange size={15} />
          <span className="text-xs font-medium">Filters</span>
        </span>

        <label className="sr-only" htmlFor="revenue-start-date">
          Start date
        </label>
        <input
          id="revenue-start-date"
          type="date"
          value={filters.startDate}
          max={filters.endDate || undefined}
          onChange={(event) => handleStart(event.target.value)}
          className="input-field w-[138px]"
          title="Start date"
        />
        <span className="text-xs text-slate-400">to</span>
        <label className="sr-only" htmlFor="revenue-end-date">
          End date
        </label>
        <input
          id="revenue-end-date"
          type="date"
          value={filters.endDate}
          min={filters.startDate || undefined}
          onChange={(event) => handleEnd(event.target.value)}
          className="input-field w-[138px]"
          title="End date"
        />

        <label className="sr-only" htmlFor="revenue-city">
          City
        </label>
        <select
          id="revenue-city"
          value={filters.cityId}
          onChange={(event) => setFilter("cityId", event.target.value)}
          className="select-field w-[150px]"
          disabled={citiesLoading && cities.length === 0}
          title={citiesError ?? "Filter every metric by city"}
        >
          <option value="">
            {citiesLoading && cities.length === 0 ? "Loading cities…" : "All cities"}
          </option>
          {cities.map((city) => (
            <option key={city.city_id} value={city.city_id}>
              {city.name}
            </option>
          ))}
        </select>

        <label className="sr-only" htmlFor="revenue-category">
          Product category
        </label>
        <select
          id="revenue-category"
          value={filters.category}
          onChange={(event) => setFilter("category", event.target.value)}
          className="select-field w-[168px]"
          disabled={categoriesLoading && categories.length === 0}
          title={categoriesError ?? "Filter by product category"}
        >
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category} value={category}>
              {category}
            </option>
          ))}
        </select>

        <label className="sr-only" htmlFor="revenue-status">
          Order status
        </label>
        <select
          id="revenue-status"
          value={filters.orderStatus}
          onChange={(event) => setFilter("orderStatus", event.target.value)}
          className="select-field w-[152px]"
          title="Order-status filter for the revenue calculations"
        >
          <option value="completed">Completed</option>
          <option value="pending">Pending</option>
          <option value="cancelled">Cancelled</option>
          <option value="all">All statuses</option>
        </select>

        <button
          type="button"
          onClick={clearFilters}
          disabled={!hasActiveFilters}
          className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RotateCcw size={14} />
          Clear filters
        </button>

        <button
          type="button"
          onClick={onExport}
          disabled={exporting}
          className="btn-primary ml-auto disabled:opacity-60"
        >
          {exporting ? (
            <Loader2 size={15} className="animate-spin" />
          ) : (
            <Download size={15} />
          )}
          {exporting ? "Preparing…" : "Export report"}
        </button>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-2xs text-slate-400">
        <span>
          Revenue basis: completed, non-returned orders · post-discount order value
        </span>
        <span className="hidden sm:inline">·</span>
        <span>
          {citiesError || categoriesError
            ? "Some filter options are unavailable"
            : "Filters apply to every KPI, chart and the export"}
        </span>
      </div>

      {filters.orderStatus !== "completed" && (
        <div className="mt-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
          This view includes <strong>{filters.orderStatus}</strong> orders. The business
          revenue definition counts completed, non-returned orders only, so use this
          filter for investigation, not for reported revenue.
        </div>
      )}
    </section>
  );
}
