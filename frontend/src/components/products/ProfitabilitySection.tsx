import { Download } from "lucide-react";

import {
  DataTable,
  Pagination,
  SelectField,
  TableCard,
} from "@/components/common/DataTable";
import type { Column } from "@/components/common/DataTable";
import { ChartSkeleton } from "@/components/common/States";
import { useTableControls } from "@/hooks/useTableControls";
import type { ProfitabilityData, ProductRow } from "@/types/products";
import { downloadCsv } from "@/utils/csv";
import { formatINR, formatPercent } from "@/utils/format";

const SORT_OPTIONS = [
  { value: "margin", label: "Gross margin %" },
  { value: "profit", label: "Gross profit" },
  { value: "unit_margin", label: "Unit margin %" },
  { value: "unit_profit", label: "Unit gross profit" },
];

const SORTERS = {
  margin: (a: ProductRow, b: ProductRow) =>
    (b.gross_margin_pct ?? -1) - (a.gross_margin_pct ?? -1),
  profit: (a: ProductRow, b: ProductRow) => b.gross_profit - a.gross_profit,
  unit_margin: (a: ProductRow, b: ProductRow) =>
    (b.unit_margin_pct ?? -1) - (a.unit_margin_pct ?? -1),
  unit_profit: (a: ProductRow, b: ProductRow) =>
    (b.unit_margin ?? -Infinity) - (a.unit_margin ?? -Infinity),
};

const COLUMNS: Column<ProductRow>[] = [
  {
    key: "product",
    header: "Product",
    render: (row) => (
      <>
        <p className="max-w-[220px] truncate font-medium text-ink-900">{row.name}</p>
        <p className="text-2xs text-slate-400">{row.product_id}</p>
      </>
    ),
  },
  {
    key: "price",
    header: "Price",
    align: "right",
    render: (row) => formatINR(row.price),
  },
  {
    key: "cost",
    header: "Cost",
    align: "right",
    render: (row) => formatINR(row.cost),
  },
  {
    key: "unit_margin",
    header: "Unit profit",
    align: "right",
    render: (row) => formatINR(row.unit_margin),
  },
  {
    key: "unit_margin_pct",
    header: "Unit margin",
    align: "right",
    render: (row) => formatPercent(row.unit_margin_pct),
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
];

export function ProfitabilitySection({
  data,
  loading,
  error,
  onRetry,
}: {
  data: ProfitabilityData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}) {
  const controls = useTableControls<ProductRow>({
    rows: data?.products ?? [],
    sorters: SORTERS,
    initialSort: "margin",
    initialPageSize: 15,
  });

  const exportCsv = () => {
    if (!data) return;
    downloadCsv(
      "venturex-product-profitability.csv",
      [
        "Product ID",
        "Product",
        "Price",
        "Cost",
        "Unit gross profit",
        "Unit margin %",
        "Units",
        "Revenue",
        "COGS",
        "Gross profit",
        "Gross margin %",
      ],
      data.products.map((row) => [
        row.product_id,
        row.name,
        row.price,
        row.cost,
        row.unit_margin,
        row.unit_margin_pct,
        row.units,
        row.revenue,
        row.cogs,
        row.gross_profit,
        row.gross_margin_pct,
      ])
    );
  };

  if (loading && !data) {
    return (
      <section className="card min-w-0 p-5">
        <h3 className="section-title">Profitability by product</h3>
        <div className="mt-4">
          <ChartSkeleton height={220} />
        </div>
      </section>
    );
  }

  return (
    <TableCard
      title="Profitability by product"
      subtitle="Unit gross profit = price − cost · gross profit = Σ(line value − line cost) · margin = gross profit / revenue"
      loading={loading}
      error={error}
      onRetry={onRetry}
      isEmpty={Boolean(data) && (data?.products.length ?? 0) === 0}
      emptyMessage="No product profitability for the selected window."
      actions={
        <button
          type="button"
          onClick={exportCsv}
          disabled={!data || data.products.length === 0}
          className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Download size={14} />
          Export CSV
        </button>
      }
      toolbar={
        <SelectField
          id="profitability-sort"
          label="Sort profitability"
          value={controls.sort}
          onChange={controls.setSort}
          options={SORT_OPTIONS}
          width="w-[190px]"
        />
      }
      footnote={
        data
          ? data.unavailable_products.length > 0
            ? `Unit figures unavailable for: ${data.unavailable_products
                .map((product) => `${product.product_id} (${product.reason})`)
                .join("; ")}`
            : data.note
          : undefined
      }
    >
      {data && (
        <dl className="grid grid-cols-2 gap-3 rounded-lg bg-slate-50/70 p-3 sm:grid-cols-4">
          {[
            { label: "Revenue", value: formatINR(data.totals.total_revenue) },
            { label: "COGS", value: formatINR(data.totals.total_cogs) },
            { label: "Gross profit", value: formatINR(data.totals.total_gross_profit) },
            {
              label: "Overall margin",
              value: formatPercent(data.totals.overall_gross_margin_pct),
            },
          ].map((item) => (
            <div key={item.label}>
              <dt className="text-2xs font-medium uppercase tracking-wide text-slate-400">
                {item.label}
              </dt>
              <dd className="mt-0.5 text-sm font-semibold tabular-nums text-ink-900">
                {item.value}
              </dd>
            </div>
          ))}
        </dl>
      )}

      <div className="mt-3">
        <DataTable
          columns={COLUMNS}
          rows={controls.visible}
          rowKey={(row) => row.product_id}
          minWidth={760}
        />
        <Pagination
          page={controls.page}
          pageCount={controls.pageCount}
          pageSize={controls.pageSize}
          total={controls.total}
          onPage={controls.setPage}
          loading={loading}
        />
      </div>
    </TableCard>
  );
}
