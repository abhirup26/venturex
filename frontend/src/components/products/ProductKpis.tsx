import {
  ArrowDownRight,
  Crown,
  IndianRupee,
  Layers,
  Package,
  Percent,
  ShoppingBasket,
  Tag,
} from "lucide-react";

import { KpiCardGrid } from "@/components/dashboard/KpiCardGrid";
import { makeKpi } from "@/components/dashboard/kpi";
import type { KpiCardSpec } from "@/components/dashboard/kpi";
import type { ProductKpis as Kpis } from "@/types/products";
import { formatINR } from "@/utils/format";

export function ProductKpis({
  data,
  error,
  onRetry,
}: {
  data: Kpis | null;
  error?: string | null;
  onRetry: () => void;
}) {
  const bestSeller = data?.best_selling_product ?? null;
  const topRevenue = data?.highest_revenue_product ?? null;
  const topMargin = data?.highest_margin_product ?? null;

  const cards: KpiCardSpec[] | null = data
    ? [
        {
          kpi: makeKpi("total_products", "Products in catalogue", data.total_products, "number"),
          icon: Package,
          hint: "Every product row in the catalogue, active or not.",
        },
        {
          kpi: makeKpi("total_units_sold", "Units sold", data.total_units_sold, "number"),
          icon: ShoppingBasket,
          hint: "SUM(order_item.quantity) for completed, non-returned orders.",
        },
        {
          kpi: makeKpi(
            "total_product_revenue",
            "Product revenue",
            data.total_product_revenue,
            "currency"
          ),
          icon: IndianRupee,
          hint: "SUM(order_item.line_value); item-level, so nothing is double counted.",
        },
        {
          kpi: makeKpi(
            "average_selling_price",
            "Average selling price",
            data.average_selling_price,
            "currency"
          ),
          icon: Tag,
          hint: "Product revenue divided by units sold.",
        },
        {
          kpi: makeKpi(
            "best_selling_product",
            "Best seller",
            bestSeller?.units_sold ?? null,
            "number",
            bestSeller
              ? `${bestSeller.name} · ${formatINR(bestSeller.revenue)}`
              : "No sales in this window"
          ),
          icon: Crown,
          hint: "Most units sold; ties broken by revenue, then product ID.",
        },
        {
          kpi: makeKpi(
            "highest_revenue_product",
            "Top revenue product",
            topRevenue?.revenue ?? null,
            "currency",
            topRevenue?.name ?? "No sales in this window"
          ),
          icon: Layers,
          hint: "Product with the highest item-level revenue.",
        },
        {
          kpi: makeKpi(
            "highest_margin_product",
            "Best gross margin",
            topMargin?.gross_margin_pct ?? null,
            "percent",
            topMargin?.name ?? "Cost data unavailable"
          ),
          icon: Percent,
          hint: "Highest gross margin = (line_value - line_cost) / line_value.",
        },
        {
          kpi: makeKpi(
            "low_performing_products_count",
            "Low performers flagged",
            data.low_performing_products_count,
            "number"
          ),
          icon: ArrowDownRight,
          hint: "Zero units, revenue under 25% of the median, or margin below 20%.",
        },
      ]
    : null;

  return (
    <>
      <KpiCardGrid cards={cards} error={error} onRetry={onRetry} />
      <p className="mt-2 text-2xs text-slate-400">
        All figures are item-level, from order_item for completed, non-returned orders in the
        selected window.
      </p>
    </>
  );
}
