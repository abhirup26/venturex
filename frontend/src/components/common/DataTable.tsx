import type { ReactNode } from "react";
import { ChevronLeft, ChevronRight, Search, X } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import { formatNumber } from "@/utils/format";

export interface Column<T> {
  key: string;
  header: ReactNode;
  align?: "left" | "right";
  render: (row: T) => ReactNode;
  cellClassName?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  minWidth?: number;
  /** Makes rows clickable and highlights the active one. */
  activeKey?: string | null;
  onRowClick?: (row: T) => void;
  /** Hide only the body rows in visual tests when they depend on live user imports. */
  maskRows?: boolean;
}

export function DataTable<T>({
  columns,
  rows,
  rowKey,
  minWidth = 720,
  activeKey,
  onRowClick,
  maskRows = false,
}: DataTableProps<T>) {
  return (
    <div className="table-shell">
      <table className="w-full border-collapse" style={{ minWidth }}>
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={[
                  "table-header whitespace-nowrap",
                  column.align === "right" ? "text-right" : "text-left",
                ].join(" ")}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody data-visual-mask={maskRows ? "table-rows" : undefined}>
          {rows.map((row) => {
            const key = rowKey(row);
            const isActive = activeKey === key;
            const interactive = Boolean(onRowClick);
            return (
              <tr
                key={key}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                onKeyDown={
                  onRowClick
                    ? (event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onRowClick(row);
                        }
                      }
                    : undefined
                }
                tabIndex={interactive ? 0 : undefined}
                className={[
                  "transition-colors",
                  interactive ? "cursor-pointer" : "",
                  isActive
                    ? "bg-blue-50/70 dark:bg-blue-500/10"
                    : interactive
                      ? "hover:bg-slate-50/80 dark:hover:bg-white/[0.03]"
                      : "",
                ].join(" ")}
              >
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className={[
                      "table-cell",
                      column.align === "right" ? "text-right tabular-nums" : "",
                      column.cellClassName ?? "",
                    ].join(" ")}
                  >
                    {column.render(row)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

interface TableCardProps {
  title: string;
  subtitle?: string;
  count?: string;
  /** Hide only the count chip in visual tests when it changes with live data. */
  countMask?: boolean;
  actions?: ReactNode;
  toolbar?: ReactNode;
  footnote?: ReactNode;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  isEmpty?: boolean;
  emptyMessage?: string;
  children: ReactNode;
}

/** Card shell shared by the Part 7 tables: header, toolbar, states, footnote. */
export function TableCard({
  title,
  subtitle,
  count,
  countMask = false,
  actions,
  toolbar,
  footnote,
  loading,
  error,
  onRetry,
  isEmpty,
  emptyMessage = "Nothing to show for the selected filters.",
  children,
}: TableCardProps) {
  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h3 className="section-title">{title}</h3>
          {subtitle && <p className="section-subtitle">{subtitle}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {count && (
            <span className="chip" data-visual-mask={countMask ? "table-count" : undefined}>
              {count}
            </span>
          )}
          {actions}
        </div>
      </header>

      {toolbar && <div className="mb-3 flex flex-wrap items-center gap-2">{toolbar}</div>}

      {error && isEmpty ? (
        <ErrorPanel message={error} onRetry={onRetry} compact />
      ) : isEmpty ? (
        <EmptyPanel message={emptyMessage} />
      ) : (
        <div>{children}</div>
      )}

      {footnote && (
        <p className="mt-3 text-2xs leading-relaxed text-slate-400 dark:text-slate-500">
          {loading ? "Refreshing… · " : ""}
          {footnote}
        </p>
      )}
    </section>
  );
}

interface SearchFieldProps {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}

export function SearchField({ id, label, value, onChange, placeholder }: SearchFieldProps) {
  return (
    <div className="relative min-w-[200px] flex-1">
      <Search
        size={14}
        className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
      />
      <label className="sr-only" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        className="input-field pl-9 pr-8"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange("")}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-ink-900 dark:hover:bg-white/5"
          aria-label={`Clear ${label.toLowerCase()}`}
        >
          <X size={13} />
        </button>
      )}
    </div>
  );
}

interface SelectFieldProps {
  id: string;
  label: string;
  value: string | number;
  onChange: (value: string) => void;
  options: { value: string | number; label: string }[];
  width?: string;
  disabled?: boolean;
}

export function SelectField({
  id,
  label,
  value,
  onChange,
  options,
  width = "w-[176px]",
  disabled,
}: SelectFieldProps) {
  return (
    <>
      <label className="sr-only" htmlFor={id}>
        {label}
      </label>
      <select
        id={id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className={`select-field ${width}`}
        disabled={disabled}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </>
  );
}

interface PaginationProps {
  page: number;
  pageCount: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  loading?: boolean;
}

export function Pagination({
  page,
  pageCount,
  pageSize,
  total,
  onPage,
  loading,
}: PaginationProps) {
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(page * pageSize, total);

  return (
    <div className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
      <p className="text-2xs text-slate-400 dark:text-slate-500">
        {loading
          ? "Refreshing…"
          : `Showing ${formatNumber(from)}–${formatNumber(to)} of ${formatNumber(total)}`}
      </p>
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={() => onPage(Math.max(1, page - 1))}
          disabled={page <= 1}
          className="btn-ghost h-8 w-8 px-0 disabled:cursor-not-allowed disabled:opacity-40"
          aria-label="Previous page"
        >
          <ChevronLeft size={15} />
        </button>
        <span className="min-w-[84px] text-center text-xs tabular-nums text-slate-500 dark:text-slate-400">
          Page {page} of {pageCount}
        </span>
        <button
          type="button"
          onClick={() => onPage(Math.min(pageCount, page + 1))}
          disabled={page >= pageCount}
          className="btn-ghost h-8 w-8 px-0 disabled:cursor-not-allowed disabled:opacity-40"
          aria-label="Next page"
        >
          <ChevronRight size={15} />
        </button>
      </div>
    </div>
  );
}
