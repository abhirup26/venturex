import { CalendarRange, RotateCcw } from "lucide-react";

import { useFilters } from "@/context/filter-context";
import { useCities } from "@/hooks/useCities";

export function CustomerFilterBar() {
  const { filters, setFilter, clearFilters, hasActiveFilters } = useFilters();
  const { cities, loading, error } = useCities();

  const handleStart = (value: string) => {
    setFilter("startDate", value);
    if (value && filters.endDate && value > filters.endDate) setFilter("endDate", value);
  };

  const handleEnd = (value: string) => {
    setFilter("endDate", value);
    if (value && filters.startDate && value < filters.startDate) setFilter("startDate", value);
  };

  return (
    <section className="card p-3" aria-label="Customer analysis filters">
      <div className="flex flex-wrap items-center gap-2">
        <span className="hidden items-center gap-1.5 pr-1 text-slate-500 sm:flex">
          <CalendarRange size={15} />
          <span className="text-xs font-medium">Analysis window</span>
        </span>

        <label className="sr-only" htmlFor="customer-start-date">
          Start date
        </label>
        <input
          id="customer-start-date"
          type="date"
          value={filters.startDate}
          max={filters.endDate || undefined}
          onChange={(event) => handleStart(event.target.value)}
          className="input-field w-[140px]"
          title="Start of the RFM analysis window"
        />
        <span className="text-xs text-slate-400">to</span>
        <label className="sr-only" htmlFor="customer-end-date">
          End date
        </label>
        <input
          id="customer-end-date"
          type="date"
          value={filters.endDate}
          min={filters.startDate || undefined}
          onChange={(event) => handleEnd(event.target.value)}
          className="input-field w-[140px]"
          title="Recency is measured from this end date"
        />

        <label className="sr-only" htmlFor="customer-city">
          City
        </label>
        <select
          id="customer-city"
          value={filters.cityId}
          onChange={(event) => setFilter("cityId", event.target.value)}
          className="select-field w-[150px]"
          disabled={loading && cities.length === 0}
          title={error ?? "Filter every customer metric by city"}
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

        <button
          type="button"
          onClick={clearFilters}
          disabled={!hasActiveFilters}
          className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RotateCcw size={14} />
          Reset window
        </button>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-2xs text-slate-400">
        <span>Recency is measured to the end of the window · Frequency and monetary values are scoped to it</span>
        <span className="hidden sm:inline">·</span>
        <span>{error ? "City options unavailable" : "Filters apply to every KPI, chart, table and profile"}</span>
      </div>
    </section>
  );
}
