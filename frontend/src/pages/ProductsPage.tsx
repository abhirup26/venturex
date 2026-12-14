import { Download } from "lucide-react";

import { PageHeader } from "@/components/common/PageHeader";
import { ClassificationSection } from "@/components/products/ClassificationSection";
import { ProductKpis } from "@/components/products/ProductKpis";
import { ProductRankingTable } from "@/components/products/ProductRankingTable";
import { ProductTrendsChart } from "@/components/products/ProductTrendsChart";
import { ProfitabilitySection } from "@/components/products/ProfitabilitySection";
import { TopProductsChart } from "@/components/products/TopProductsChart";
import { useFilters } from "@/context/FilterContext";
import { useCategories } from "@/hooks/useCategories";
import { useProductIntel } from "@/hooks/useProductIntel";
import { downloadCsv } from "@/utils/csv";

export function ProductsPage() {
  const { filters, setFilter } = useFilters();
  const { categories, loading: categoriesLoading } = useCategories();
  const { loading, errors, summary, top, profitability, classification, trends, refresh } =
    useProductIntel(filters);

  const errorCount = Object.values(errors).filter(Boolean).length;

  const exportRanking = () => {
    downloadCsv(
      "venturex-product-performance.csv",
      [
        "Product ID",
        "Product",
        "Category",
        "Units",
        "Orders",
        "Revenue",
        "Gross profit",
        "Gross margin %",
      ],
      (top?.products ?? []).map((row) => [
        row.product_id,
        row.name,
        row.category,
        row.units,
        row.orders,
        row.revenue,
        row.gross_profit,
        row.gross_margin_pct,
      ])
    );
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Product Performance"
        description="Best and worst sellers, revenue and margin per product, monthly demand trends and a rule-based classification of the catalogue. Every figure is item-level from order_item, so joining orders never double counts revenue."
        period={summary?.period ?? trends?.period ?? null}
        loading={loading}
        errorCount={errorCount}
        onRetry={refresh}
        actions={
          <button
            type="button"
            onClick={exportRanking}
            disabled={!top || top.products.length === 0}
            className="btn-ghost disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Download size={14} />
            Export ranking
          </button>
        }
      />

      <div className="card flex flex-col gap-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <label
            className="text-2xs font-medium uppercase tracking-wide text-slate-400"
            htmlFor="product-category-filter"
          >
            Category
          </label>
          <select
            id="product-category-filter"
            value={filters.category}
            onChange={(event) => setFilter("category", event.target.value)}
            className="select-field w-[200px]"
            disabled={categoriesLoading && categories.length === 0}
          >
            <option value="">
              {categoriesLoading && categories.length === 0
                ? "Loading categories…"
                : "All categories"}
            </option>
            {categories.map((category) => (
              <option key={category} value={category}>
                {category}
              </option>
            ))}
          </select>
          <span className="text-2xs text-slate-400">
            Applies to every card, chart and table on this page.
          </span>
        </div>
      </div>

      <section aria-label="Product key performance indicators">
        <ProductKpis
          data={summary?.kpis ?? null}
          error={errors.summary}
          onRetry={refresh}
        />
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ProductTrendsChart
          data={trends}
          loading={loading}
          error={errors.trends}
          onRetry={refresh}
        />
        <TopProductsChart data={top} loading={loading} error={errors.top} onRetry={refresh} />
      </div>

      <ProductRankingTable
        data={top}
        loading={loading}
        error={errors.top}
        onRetry={refresh}
      />

      <ProfitabilitySection
        data={profitability}
        loading={loading}
        error={errors.profitability}
        onRetry={refresh}
      />

      <ClassificationSection
        data={classification}
        loading={loading}
        error={errors.classification}
        onRetry={refresh}
      />
    </div>
  );
}
