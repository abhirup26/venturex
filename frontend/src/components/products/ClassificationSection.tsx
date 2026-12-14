import { useState } from "react";
import { ChevronDown, ChevronRight, Download } from "lucide-react";

import { EmptyPanel, ErrorPanel, ChartSkeleton } from "@/components/common/States";
import type { ClassificationData } from "@/types/products";
import { downloadCsv } from "@/utils/csv";
import { formatINR, formatNumber, formatPercent } from "@/utils/format";

const BUCKET_ORDER = [
  "Star Products",
  "High Revenue Products",
  "High Margin Products",
  "Growth Opportunities",
  "Underperforming Products",
];

const BUCKET_TONE: Record<string, string> = {
  "Star Products": "border-emerald-200 bg-emerald-50/60 text-emerald-700",
  "High Revenue Products": "border-blue-200 bg-blue-50/60 text-blue-700",
  "High Margin Products": "border-teal-200 bg-teal-50/60 text-teal-700",
  "Growth Opportunities": "border-amber-200 bg-amber-50/60 text-amber-700",
  "Underperforming Products": "border-slate-200 bg-slate-50 text-slate-600",
};

export function ClassificationSection({
  data,
  loading,
  error,
  onRetry,
}: {
  data: ClassificationData | null;
  loading: boolean;
  error?: string | null;
  onRetry: () => void;
}) {
  const [open, setOpen] = useState<string | null>("Star Products");

  const exportCsv = () => {
    if (!data) return;
    const rows: (string | number | null)[][] = [];
    BUCKET_ORDER.forEach((bucket) => {
      const group = data.buckets[bucket];
      group?.products.forEach((product) => {
        rows.push([
          bucket,
          product.product_id,
          product.name,
          product.category,
          product.units,
          product.revenue,
          product.gross_profit,
          product.gross_margin_pct,
        ]);
      });
    });
    downloadCsv(
      "venturex-product-classification.csv",
      [
        "Bucket",
        "Product ID",
        "Product",
        "Category",
        "Units",
        "Revenue",
        "Gross profit",
        "Gross margin %",
      ],
      rows
    );
  };

  return (
    <section className="card min-w-0 p-5">
      <header className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="section-title">Product classification</h3>
          <p className="section-subtitle">
            Transparent, first-match rules with thresholds computed from this
            window &mdash; each product sits in exactly one bucket
          </p>
        </div>
        <button
          type="button"
          onClick={exportCsv}
          disabled={!data}
          className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Download size={14} />
          Export CSV
        </button>
      </header>

      {error && !data && <ErrorPanel message={error} onRetry={onRetry} compact />}
      {loading && !data && <ChartSkeleton height={180} />}
      {data && !data.buckets["Star Products"] && (
        <EmptyPanel message="No products to classify for the selected window." />
      )}

      {data && (
        <>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {BUCKET_ORDER.map((bucket) => {
              const group = data.buckets[bucket] ?? {
                product_count: 0,
                products: [],
                total_revenue: 0,
                total_units: 0,
                total_gross_profit: 0,
                avg_gross_margin_pct: null,
              };
              const isOpen = open === bucket;
              return (
                <div
                  key={bucket}
                  className={[
                    "rounded-lg border p-3",
                    BUCKET_TONE[bucket] ?? "border-line bg-white",
                  ].join(" ")}
                >
                  <button
                    type="button"
                    onClick={() => setOpen(isOpen ? null : bucket)}
                    className="flex w-full items-start justify-between gap-2 text-left"
                    aria-expanded={isOpen}
                  >
                    <span>
                      <span className="block text-xs font-semibold">{bucket}</span>
                      <span className="mt-1 block text-2xs opacity-80">
                        {formatNumber(group.product_count)} products ·{" "}
                        {formatINR(group.total_revenue)}
                      </span>
                    </span>
                    {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                  </button>

                  <dl className="mt-2 grid grid-cols-2 gap-1.5 text-2xs">
                    <div>
                      <dt className="opacity-70">Units</dt>
                      <dd className="font-medium tabular-nums">
                        {formatNumber(group.total_units)}
                      </dd>
                    </div>
                    <div>
                      <dt className="opacity-70">Avg margin</dt>
                      <dd className="font-medium tabular-nums">
                        {formatPercent(group.avg_gross_margin_pct)}
                      </dd>
                    </div>
                  </dl>

                  <p className="mt-2 text-2xs leading-relaxed opacity-80">
                    {data.classification_rules[bucket]}
                  </p>

                  {isOpen && group.products.length > 0 && (
                    <ul className="mt-2 max-h-[190px] space-y-1 overflow-y-auto border-t border-current/10 pt-2">
                      {group.products.map((product) => (
                        <li
                          key={product.product_id}
                          className="flex items-center justify-between gap-2 text-2xs"
                        >
                          <span className="truncate">{product.name}</span>
                          <span className="shrink-0 tabular-nums opacity-80">
                            {formatINR(product.revenue)}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>

          <p className="mt-3 text-2xs leading-relaxed text-slate-400">
            {data.trend_basis}. {data.note}
          </p>
        </>
      )}
    </section>
  );
}
