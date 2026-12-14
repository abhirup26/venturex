// Response shapes for the Part 7 product performance endpoints.

import type { Period } from "@/types/api";

export interface ProductKpis {
  total_products: number;
  total_units_sold: number;
  total_product_revenue: number;
  average_selling_price: number | null;
  best_selling_product: {
    product_id: string;
    name: string;
    units_sold: number;
    revenue: number;
  } | null;
  highest_revenue_product: {
    product_id: string;
    name: string;
    revenue: number;
  } | null;
  highest_margin_product: {
    product_id: string;
    name: string;
    gross_margin_pct: number | null;
    revenue: number;
  } | null;
  low_performing_products_count: number;
}

export interface ProductSummaryData {
  period: Period;
  filters_applied: Record<string, unknown>;
  kpis: ProductKpis;
  definitions: Record<string, string>;
  note: string;
}

export interface ProductRow {
  product_id: string;
  name: string;
  category: string | null;
  subcategory: string | null;
  price: number;
  cost: number | null;
  cost_available: boolean;
  unit_margin: number | null;
  unit_margin_pct: number | null;
  is_active: boolean;
  units: number;
  orders: number;
  revenue: number;
  cogs: number;
  gross_profit: number;
  gross_margin_pct: number | null;
  share_of_revenue_pct?: number | null;
  monthly_trend_slope?: number | null;
}

export interface ProductTopData {
  period: Period;
  products: ProductRow[];
  limit: number;
  sort: string;
  catalogue_size: number;
  note: string;
}

export interface ProfitabilityData {
  period: Period;
  products: ProductRow[];
  limit: number;
  sort: string;
  catalogue_size: number;
  totals: {
    total_revenue: number;
    total_cogs: number;
    total_gross_profit: number;
    overall_gross_margin_pct: number | null;
  };
  unavailable_products: { product_id: string; reason: string }[];
  definitions: Record<string, string>;
  note: string;
}

export interface ClassificationBucket {
  product_count: number;
  products: ProductRow[];
  total_revenue: number;
  total_units: number;
  total_gross_profit: number;
  avg_gross_margin_pct: number | null;
}

export interface ClassificationData {
  period: Period;
  buckets: Record<string, ClassificationBucket>;
  thresholds: Record<string, string | number>;
  classification_rules: Record<string, string>;
  trend_basis: string;
  note: string;
}

export interface TrendMonth {
  month: string;
  revenue: number;
  units: number;
  orders: number;
  active_products: number;
  average_selling_price: number | null;
  revenue_growth_pct: number | null;
  share_of_total_revenue_pct: number | null;
}

export interface TrendsData {
  period: Period;
  months: TrendMonth[];
  total_revenue: number;
  total_units: number;
  total_orders: number;
  definitions: Record<string, string>;
  note: string;
}
