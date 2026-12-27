import { createContext, useContext } from "react";

import type { FilterState } from "@/types/api";

export interface FilterContextValue {
  filters: FilterState;
  search: string;
  hasActiveFilters: boolean;
  setFilter: (key: keyof FilterState, value: string) => void;
  setSearch: (value: string) => void;
  clearFilters: () => void;
}

export const EMPTY_FILTERS: FilterState = {
  startDate: "",
  endDate: "",
  cityId: "",
  category: "",
  orderStatus: "completed",
};

export const FilterContext = createContext<FilterContextValue | null>(null);

export function useFilters(): FilterContextValue {
  const context = useContext(FilterContext);
  if (!context) {
    throw new Error("useFilters must be used inside a FilterProvider");
  }
  return context;
}
