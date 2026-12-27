import { CalendarRange, Loader2, RotateCcw } from "lucide-react";

import { useFilters } from "@/context/filter-context";
import { useCities } from "@/hooks/useCities";
import { useCategories } from "@/hooks/useCategories";

export function FilterBar() {
  const { filters, setFilter, clearFilters, hasActiveFilters } = useFilters();
  const { cities, loading, error } = useCities();
  const { categories } = useCategories();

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
    <div className="flex flex-col gap-2 xl:flex-row xl:items-center">
      <div className="flex flex-wrap items-center gap-2">
        <div className="hidden items-center gap-1.5 pr-1 text-slate-500 sm:flex">
          <CalendarRange size={15} />
          <span className="text-xs font-medium">Filters</span>
        </div>

        <label className="sr-only" htmlFor="start-date">
          Start date
        </label>
        <input
          id="start-date"
          type="date"
          value={filters.startDate}
          max={filters.endDate || undefined}
          onChange={(event) => handleStart(event.target.value)}
          className="input-field w-[140px]"
        />
        <span className="text-xs text-slate-400">to</span>
        <label className="sr-only" htmlFor="end-date">
          End date
        </label>
        <input
          id="end-date"
          type="date"
          value={filters.endDate}
          min={filters.startDate || undefined}
          onChange={(event) => handleEnd(event.target.value)}
          className="input-field w-[140px]"
        />

        <label className="sr-only" htmlFor="city-filter">
          City
        </label>
        <select
          id="city-filter"
          value={filters.cityId}
          onChange={(event) => setFilter("cityId", event.target.value)}
          className="select-field w-[160px]"
          disabled={loading && cities.length === 0}
          title={error ?? "Filter every metric by city"}
        >
          <option value="">
            {loading && cities.length === 0 ? "Loading cities…" : "All cities"}
          </option>
          {cities.map((city) => (
            <option key={city.city_id} value={city.city_id}>
              {city.name}
            </option>
          ))}
        </select>

        <label className="sr-only" htmlFor="category-filter">
          Category
        </label>
        <select
          id="category-filter"
          value={filters.category}
          onChange={(event) => setFilter("category", event.target.value)}
          className="select-field h-9 max-w-[220px] text-xs"
        >
          <option value="">All categories</option>
          {categories.map((category) => (
            <option key={category} value={category}>
              {category}
            </option>
          ))}
        </select>

        <label className="sr-only" htmlFor="order-status-filter">
          Order status
        </label>
        <select
          id="order-status-filter"
          value={filters.orderStatus}
          onChange={(event) => setFilter("orderStatus", event.target.value)}
          className="select-field h-9 max-w-[220px] text-xs"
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
          Reset filters
        </button>
      </div>

      <div className="flex items-center gap-2 text-2xs text-slate-400 xl:ml-auto xl:whitespace-nowrap">
        {loading && <Loader2 size={12} className="animate-spin" />}
        <span>
          {error
            ? "Cities unavailable — backend not reachable"
            : "Applies to every card and chart"}
        </span>
      </div>
    </div>
  );
}
