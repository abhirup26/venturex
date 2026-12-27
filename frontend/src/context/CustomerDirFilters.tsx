import { useCallback, useMemo, useState } from "react";
import type { ReactNode } from "react";

import {
  CustomerDirFiltersContext,
  type CustomerDirFiltersValue,
} from "@/context/customer-dir-context";
import type { DirectoryControls } from "@/components/customers/CustomerTable";

const DEFAULT_SEARCH = "";
const DEFAULT_SEGMENT = "";
const DEFAULT_SORT = "revenue";
const DEFAULT_PAGE = 1;
const DEFAULT_LIMIT = 25;

export function CustomerDirFiltersProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<DirectoryControls>({
    search: DEFAULT_SEARCH,
    segment: DEFAULT_SEGMENT,
    sort: DEFAULT_SORT,
    page: DEFAULT_PAGE,
    limit: DEFAULT_LIMIT,
  });

  const onChange = useCallback(
    (next: Partial<DirectoryControls>) => {
      setState((current) => {
        if (
          next.page === undefined &&
          next.limit === undefined &&
          next.search === undefined &&
          next.segment === undefined &&
          next.sort === undefined
        ) {
          return current;
        }
        return { ...current, ...next };
      });
    },
    [],
  );

  const value = useMemo<CustomerDirFiltersValue>(
    () => ({
      search: state.search,
      segment: state.segment,
      sort: state.sort,
      page: state.page,
      limit: state.limit,
      onChange,
    }),
    [state, onChange],
  );

  return (
    <CustomerDirFiltersContext.Provider value={value}>{children}</CustomerDirFiltersContext.Provider>
  );
}
