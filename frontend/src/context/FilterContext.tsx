import { createContext, useCallback, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";

import type { FilterState } from "@/types/api";

interface FilterContextValue {
  filters: FilterState;
  search: string;
  hasActiveFilters: boolean;
  setFilter: (key: keyof FilterState, value: string) => void;
  setSearch: (value: string) => void;
  clearFilters: () => void;
}

const EMPTY_FILTERS: FilterState = {
  startDate: "",
  endDate: "",
  cityId: "",
  category: "",
  orderStatus: "completed",
};

const FilterContext = createContext<FilterContextValue | null>(null);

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

export function useFilters(): FilterContextValue {
  const context = useContext(FilterContext);
  if (!context) {
    throw new Error("useFilters must be used inside a FilterProvider");
  }
  return context;
}
