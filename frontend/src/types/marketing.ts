// Response shapes for the Part 7 marketing intelligence endpoints.

import type { Period } from "@/types/api";

export interface MarketingKpis {
  total_campaigns: number;
  total_discount_expenditure: number;
  campaign_revenue: number;
  orders_using_discounts: number;
  discounted_order_percentage: number | null;
  average_discount_per_order: number | null;
  campaign_roi_pct: number | null;
  repeat_purchase_rate_for_campaign_customers: number | null;
}

export interface MarketingSummaryData {
  period: Period;
  filters_applied: Record<string, unknown>;
  kpis: MarketingKpis;
  totals: {
    total_revenue: number;
    total_orders: number;
    discount_spend: number;
    discounted_revenue: number;
    undiscounted_revenue: number;
    undiscounted_orders: number;
  };
  definitions: Record<string, string>;
  note: string;
}

export interface RoiCampaign {
  campaign_id: string;
  name: string;
  channel: string | null;
  start_date: string;
  end_date: string | null;
  spend: number;
  attributed_revenue: number;
  attributed_orders: number;
  incremental_roi_pct: number | null;
  incremental_roi_note: string;
  roi_pct: number | null;
  roi_available: boolean;
  roi_basis: string;
  return_on_spend_pct: number | null;
  return_on_spend_available: boolean;
  return_on_spend_basis: string;
}

export interface RoiData {
  period: Period;
  formula: string;
  formula_note: string;
  programme: {
    campaign_cost: number;
    attributed_revenue: number;
    incremental_profit: number | null;
    incremental_profit_available: boolean;
    roi_pct: number | null;
    roi_available: boolean;
    return_on_spend_pct: number | null;
    return_on_spend_available: boolean;
  };
  per_campaign: RoiCampaign[];
  unavailable: Record<string, string>;
  definitions: Record<string, string>;
  note: string;
}

export interface SegmentDiscountRow {
  segment: string;
  orders_using_discounts: number;
  discount_taken: number;
  revenue: number;
  share_of_discount_spend_pct: number | null;
}

export interface SegmentCampaignRow {
  segment: string;
  customers: number;
  attributed_orders: number;
  attributed_revenue: number;
}

export interface DiscountUser {
  customer_id: string;
  name: string | null;
  discount_taken?: number;
  discount_orders: number;
}

export interface CustomerSegmentsData {
  period: Period;
  discount_by_segment: SegmentDiscountRow[];
  campaign_engagement_by_segment: SegmentCampaignRow[];
  repeat_purchase_rate_for_campaign_customers: number | null;
  high_value_customers_receiving_discounts: DiscountUser[];
  frequent_discount_users: DiscountUser[];
  unavailable: Record<string, string>;
  segment_basis: string;
  definitions: Record<string, string>;
  note: string;
}
