import { Download } from "lucide-react";

import {
  DataTable,
  Pagination,
  SearchField,
  SelectField,
  TableCard,
} from "@/components/common/DataTable";
import type { Column } from "@/components/common/DataTable";
import { useTableControls } from "@/hooks/useTableControls";
import type { ProductRow, ProductTopData } from "@/types/products";
import { downloadCsv } from "@/utils/csv";
import { formatINR, formatNumber, formatPercent } from "@/utils/format";

const SORT_OPTIONS = [
  { value: "revenue", label: "Revenue (high to low)" },
  { value: "units", label: "Units (high to low)" },
  { value: "gross_profit", label: "Gross profit (high to low)" },
  { value: "margin", label: "Gross margin (high to low)" },
  { value: "name", label: "Name (A–Z)" },
];

const PAGE_SIZES = [10, 25, 50, 100].map((size) => ({
  value: size,
  label: `${size} rows`,
}));

const SORTERS = {
  revenue: (a: ProductRow, b: ProductRow) => b.revenue - a.revenue,
  units: (a: ProductRow, b: ProductRow) => b.units - a.units || b.revenue - a.revenue,
  gross_profit: (a: ProductRow, b: ProductRow) => b.gross_profit - a.gross_profit,
  margin: (a: ProductRow, b: ProductRow) =>
    (b.gross_margin_pct ?? -1) - (a.gross_margin_pct ?? -1),
  name: (a: ProductRow, b: ProductRow) => a.name.localeCompare(b.name),
};

function matchesProduct(row: ProductRow, query: string): boolean {
  return (
    row.name.toLowerCase().includes(query) ||
    row.product_id.toLowerCase().includes(query) ||
    (row.category ?? "").toLowerCase().includes(query)
  );
}

const COLUMNS: Column<ProductRow>[] = [
  {
    key: "product",
    header: "Product",
    render: (row) => (
      <>
        <p className="max-w-[220px] truncate font-medium text-ink-900">{row.name}</p>
        <p className="text-2xs text-slate-400">
          {row.product_id}
          {row.is_active ? "" : " · inactive"}
        </p>
      </>
    ),
  },
  {
    key: "category",
    header: "Category",
    cellClassName: "text-xs",
    render: (row) => row.category ?? "—",
  },
  {
    key: "units",
    header: "Units",
    align: "right",
    render: (row) => formatNumber(row.units),
  },
  {
    key: "orders",
    header: "Orders",
    align: "right",
    render: (row) => formatNumber(row.orders),
  },
  {
    key: "revenue",
    header: "Revenue",
    align: "right",
    render: (row) => formatINR(row.revenue),
  },
  {
    key: "gross_profit",
    header: "Gross profit",
    align: "right",
    render: (row) => formatINR(row.gross_profit),
  },
  {
    key: "margin",
    header: "Margin",
    align: "right",
    render: (row) => formatPercent(row.gross_margin_pct),
  },
  {
    key: "share",
    header: "Share",
    align: "right",
    cellClassName: "text-xs text-slate-500",
    render: (row) => formatPercent(row.share_of_revenue_pct),
  },
];

export function ProductRankingTable({
  data,
  loading,
  error,
  onRetry,
}: {
  data: ProductTopData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}) {
  const controls = useTableControls<ProductRow>({
    rows: data?.products ?? [],
    matches: matchesProduct,
    sorters: SORTERS,
    initialSort: "revenue",
  });

  const exportCsv = () => {
    downloadCsv(
      "venturex-product-ranking.csv",
      [
        "Product ID",
        "Product",
        "Category",
        "Units",
        "Orders",
        "Revenue",
        "COGS",
        "Gross profit",
        "Gross margin %",
        "% of catalogue revenue",
      ],
      controls.filtered.map((row) => [
        row.product_id,
        row.name,
        row.category,
        row.units,
        row.orders,
        row.revenue,
        row.cogs,
        row.gross_profit,
        row.gross_margin_pct,
        row.share_of_revenue_pct,
      ])
    );
  };

  return (
    <TableCard
      title="Product ranking"
      subtitle="Every product with at least one line in the window, searchable and sortable"
      count={`${formatNumber(controls.total)} products`}
      loading={loading}
      error={error}
      onRetry={onRetry}
      isEmpty={Boolean(data) && controls.total === 0}
      emptyMessage={
        controls.query
          ? `No product matches “${controls.query.trim()}” in this window.`
          : "No product sales in the selected window."
      }
      actions={
        <button
          type="button"
          onClick={exportCsv}
          disabled={controls.total === 0}
          className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Download size={14} />
          Export CSV
        </button>
      }
      toolbar={
        <>
          <SearchField
            id="product-search"
            label="Search products"
            value={controls.query}
            onChange={controls.setQuery}
            placeholder="Search by product name, ID or category…"
          />
          <SelectField
            id="product-sort"
            label="Sort products"
            value={controls.sort}
            onChange={controls.setSort}
            options={SORT_OPTIONS}
            width="w-[210px]"
          />
          <SelectField
            id="product-page-size"
            label="Rows per page"
            value={controls.pageSize}
            onChange={(value) => controls.setPageSize(Number(value))}
            options={PAGE_SIZES}
            width="w-[110px]"
          />
        </>
      }
      footnote="Revenue is SUM(order_item.line_value) and COGS is SUM(order_item.line_cost) for completed, non-returned orders. Share is the product's slice of catalogue revenue in the window."
    >
      <DataTable
        columns={COLUMNS}
        rows={controls.visible}
        rowKey={(row) => row.product_id}
        minWidth={880}
      />
      <Pagination
        page={controls.page}
        pageCount={controls.pageCount}
        pageSize={controls.pageSize}
        total={controls.total}
        onPage={controls.setPage}
        loading={loading}
      />
    </TableCard>
  );
}
