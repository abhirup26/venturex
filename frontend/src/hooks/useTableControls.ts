import { useCallback, useEffect, useMemo, useState } from "react";

interface TableControlsOptions<T> {
  rows: T[];
  /** Whether a row matches the search box. */
  matches?: (row: T, query: string) => boolean;
  /** Comparators keyed by sort option; the first entry is the fallback. */
  sorters: Record<string, (a: T, b: T) => number>;
  initialSort: string;
  initialPageSize?: number;
  /** Optional controlled starting search, e.g. from a URL query parameter. */
  initialQuery?: string;
}

/**
 * Search, sort and pagination for an in-memory table.
 *
 * Any control change resets to page 1, which is what every table on the Part 7
 * pages wants; callers no longer repeat that bookkeeping.
 */
export function useTableControls<T>({
  rows,
  matches,
  sorters,
  initialSort,
  initialPageSize = 10,
  initialQuery = "",
}: TableControlsOptions<T>) {
  const [query, setQueryState] = useState(initialQuery);
  const [sort, setSortState] = useState(initialSort);
  const [pageSize, setPageSizeState] = useState(initialPageSize);
  const [page, setPage] = useState(1);

  const setQuery = useCallback((value: string) => {
    setQueryState(value);
    setPage(1);
  }, []);

  useEffect(() => {
    setQueryState(initialQuery);
    setPage(1);
  }, [initialQuery]);

  const setSort = useCallback((value: string) => {
    setSortState(value);
    setPage(1);
  }, []);

  const setPageSize = useCallback((value: number) => {
    setPageSizeState(value);
    setPage(1);
  }, []);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle || !matches) return rows;
    return rows.filter((row) => matches(row, needle));
  }, [rows, query, matches]);

  const sorted = useMemo(() => {
    const comparator = sorters[sort] ?? Object.values(sorters)[0];
    return comparator ? [...filtered].sort(comparator) : filtered;
  }, [filtered, sorters, sort]);

  const pageCount = Math.max(Math.ceil(sorted.length / pageSize), 1);
  const currentPage = Math.min(page, pageCount);
  const visible = sorted.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  return {
    query,
    setQuery,
    sort,
    setSort,
    pageSize,
    setPageSize,
    page: currentPage,
    setPage,
    pageCount,
    visible,
    total: sorted.length,
    /** Rows after search + sort, for CSV export. */
    filtered: sorted,
  };
}
