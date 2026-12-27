import { useCallback, useMemo, useState } from "react";
import type { ReactNode } from "react";

import {
  EMPTY_FILTERS,
  FilterContext,
  type FilterContextValue,
} from "@/context/filter-context";
import type { FilterState } from "@/types/api";

export function FilterProvider({ children }: { children: ReactNode }) {
  const [filters, setFilters] = useState<FilterState>(EMPTY_FILTERS);
  const [search, setSearch] = useState("");

  const setFilter = useCallback((key: keyof FilterState, value: string) => {
    setFilters((current) => ({ ...current, [key]: value }));
  }, []);

  const clearFilters = useCallback(() => setFilters(EMPTY_FILTERS), []);

  const value = useMemo<FilterContextValue>(
    () => ({
      filters,
      search,
      hasActiveFilters: Boolean(
        filters.startDate ||
          filters.endDate ||
          filters.cityId ||
          filters.category ||
          filters.orderStatus !== "completed"
      ),
      setFilter,
      setSearch,
      clearFilters,
    }),
    [filters, search, setFilter, clearFilters]
  );

  return <FilterContext.Provider value={value}>{children}</FilterContext.Provider>;
}
