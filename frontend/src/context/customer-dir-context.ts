import { createContext, useContext } from "react";

import type { DirectoryControls } from "@/components/customers/CustomerTable";

export interface CustomerDirFiltersValue {
  search: string;
  segment: string;
  sort: string;
  page: number;
  limit: number;
  onChange: (next: Partial<DirectoryControls>) => void;
}

export const CustomerDirFiltersContext = createContext<CustomerDirFiltersValue>(null!);

export function useCustomerDirFilters(): CustomerDirFiltersValue {
  const context = useContext(CustomerDirFiltersContext);
  if (!context || context.onChange === undefined) {
    throw new Error("useCustomerDirFilters must be used inside a CustomerDirFiltersProvider");
  }
  return context;
}
