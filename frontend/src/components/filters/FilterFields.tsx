import { useFilters } from "@/context/FilterContext";
import type { CityOption } from "@/types/api";

interface FilterDateRangeProps {
  idPrefix: string;
  startTitle?: string;
  endTitle?: string;
  inputClassName?: string;
}

export function FilterDateRange({
  idPrefix,
  startTitle = "Start date",
  endTitle = "End date",
  inputClassName = "input-field w-[140px]",
}: FilterDateRangeProps) {
  const { filters, setFilter } = useFilters();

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

  const openPicker = (event: React.MouseEvent<HTMLInputElement>) => {
    const input = event.currentTarget;
    if (typeof input.showPicker === "function") {
      try {
        input.showPicker();
      } catch {
        // Ignore: the browser blocks picker calls outside a user gesture.
      }
    }
  };

  return (
    <>
      <label className="sr-only" htmlFor={`${idPrefix}start-date`}>
        Start date
      </label>
      <input
        id={`${idPrefix}start-date`}
        type="date"
        value={filters.startDate}
        max={filters.endDate || undefined}
        onChange={(event) => handleStart(event.target.value)}
        onClick={openPicker}
        className={`${inputClassName} cursor-pointer`}
        title={startTitle}
      />
      <span className="text-xs text-slate-400">to</span>
      <label className="sr-only" htmlFor={`${idPrefix}end-date`}>
        End date
      </label>
      <input
        id={`${idPrefix}end-date`}
        type="date"
        value={filters.endDate}
        min={filters.startDate || undefined}
        onChange={(event) => handleEnd(event.target.value)}
        onClick={openPicker}
        className={`${inputClassName} cursor-pointer`}
        title={endTitle}
      />
    </>
  );
}

interface CityFilterSelectProps {
  id: string;
  cities: CityOption[];
  loading: boolean;
  error: string | null;
  className?: string;
  title?: string;
}

export function CityFilterSelect({
  id,
  cities,
  loading,
  error,
  className = "select-field w-[150px]",
  title = "Filter every metric by city",
}: CityFilterSelectProps) {
  const { filters, setFilter } = useFilters();

  return (
    <>
      <label className="sr-only" htmlFor={id}>
        City
      </label>
      <select
        id={id}
        value={filters.cityId}
        onChange={(event) => setFilter("cityId", event.target.value)}
        className={className}
        disabled={loading && cities.length === 0}
        title={error ?? title}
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
    </>
  );
}

interface CategoryFilterSelectProps {
  id: string;
  categories: string[];
  loading: boolean;
  error: string | null;
  className?: string;
  title?: string;
}

export function CategoryFilterSelect({
  id,
  categories,
  loading,
  error,
  className = "select-field w-[168px]",
  title = "Filter by product category",
}: CategoryFilterSelectProps) {
  const { filters, setFilter } = useFilters();

  return (
    <>
      <label className="sr-only" htmlFor={id}>
        Product category
      </label>
      <select
        id={id}
        value={filters.category}
        onChange={(event) => setFilter("category", event.target.value)}
        className={className}
        disabled={loading && categories.length === 0}
        title={error ?? title}
      >
        <option value="">
          {loading && categories.length === 0 ? "Loading categories…" : "All categories"}
        </option>
        {categories.map((category) => (
          <option key={category} value={category}>
            {category}
          </option>
        ))}
      </select>
    </>
  );
}

interface OrderStatusFilterSelectProps {
  id: string;
  className?: string;
  title?: string;
}

export function OrderStatusFilterSelect({
  id,
  className = "select-field w-[152px]",
  title = "Order-status filter",
}: OrderStatusFilterSelectProps) {
  const { filters, setFilter } = useFilters();

  return (
    <>
      <label className="sr-only" htmlFor={id}>
        Order status
      </label>
      <select
        id={id}
        value={filters.orderStatus}
        onChange={(event) => setFilter("orderStatus", event.target.value)}
        className={className}
        title={title}
      >
        <option value="completed">Completed</option>
        <option value="pending">Pending</option>
        <option value="cancelled">Cancelled</option>
        <option value="all">All statuses</option>
      </select>
    </>
  );
}
