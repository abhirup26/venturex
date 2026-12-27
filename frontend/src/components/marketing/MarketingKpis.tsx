import {
  BadgePercent,
  Megaphone,
  Percent,
  Receipt,
  Repeat2,
  ShoppingCart,
  Tag,
  TrendingDown,
} from "lucide-react";

import { KpiCardGrid } from "@/components/dashboard/KpiCardGrid";
import { makeKpi } from "@/components/dashboard/kpi";
import type { KpiCardSpec } from "@/components/dashboard/kpi";
import type { MarketingKpis as Kpis } from "@/types/marketing";

export function MarketingKpis({
  data,
  error,
  onRetry,
}: {
  data: Kpis | null;
  error?: string | null;
  onRetry: () => void;
}) {
  const cards: KpiCardSpec[] | null = data
    ? [
        {
          kpi: makeKpi("total_campaigns", "Campaigns", data.total_campaigns, "number"),
          icon: Megaphone,
          hint: "Marketing campaigns defined for the selected city and window.",
        },
        {
          kpi: makeKpi(
            "total_discount_expenditure",
            "Discount spend",
            data.total_discount_expenditure,
            "currency"
          ),
          icon: Tag,
          hint: "SUM(discount_usage.discount_applied) on completed, non-returned orders.",
        },
        {
          kpi: makeKpi(
            "orders_using_discounts",
            "Discounted orders",
            data.orders_using_discounts,
            "number"
          ),
          icon: ShoppingCart,
          hint: "Distinct completed orders that carry a discount_usage row.",
        },
        {
          kpi: makeKpi(
            "discounted_order_percentage",
            "Share of orders discounted",
            data.discounted_order_percentage,
            "percent"
          ),
          icon: Percent,
          hint: "Discounted orders divided by all completed orders.",
        },
        {
          kpi: makeKpi(
            "average_discount_per_order",
            "Average discount",
            data.average_discount_per_order,
            "currency"
          ),
          icon: Receipt,
          hint: "Discount spend divided by discounted orders.",
        },
        {
          kpi: makeKpi(
            "campaign_revenue",
            "Attributed revenue",
            data.campaign_revenue,
            "currency",
            "Attributed via campaign_usage — not total company revenue"
          ),
          icon: BadgePercent,
          hint: "SUM(campaign_usage.conversion_value) for orders in scope.",
        },
        {
          kpi: makeKpi(
            "campaign_roi_pct",
            "Attributed ROI",
            data.campaign_roi_pct,
            "percent",
            "Attributed ROI, not incremental profit ROI"
          ),
          icon: TrendingDown,
          hint: "(attributed revenue − spend) / spend × 100.",
        },
        {
          kpi: makeKpi(
            "repeat_purchase_rate_for_campaign_customers",
            "Campaign repeat rate",
            data.repeat_purchase_rate_for_campaign_customers,
            "percent"
          ),
          icon: Repeat2,
          hint: "Campaign customers with 2+ completed orders divided by all campaign customers.",
        },
      ]
    : null;

  return <KpiCardGrid cards={cards} error={error} onRetry={onRetry} />;
}
