export const MARKET_FACTORS = [
  { key: "demand_potential", negative: false },
  { key: "order_growth", negative: false },
  { key: "revenue_potential", negative: false },
  { key: "average_order_value", negative: false },
  { key: "contribution_margin", negative: false },
  { key: "competition_intensity", negative: true },
  { key: "delivery_cost", negative: true },
] as const;

export const FACTOR_LABELS: Record<string, string> = {
  demand_potential: "Demand potential (population)",
  order_growth: "Order growth rate",
  revenue_potential: "Revenue potential (population proxy)",
  average_order_value: "Average order value",
  contribution_margin: "Contribution margin",
  competition_intensity: "Competition intensity",
  delivery_cost: "Delivery cost per order",
};

export const FACTOR_DESCRIPTIONS: Record<string, string> = {
  demand_potential: "City population estimate as a proxy for total addressable demand.",
  order_growth: "Seeded year-on-year order growth rate for the city.",
  revenue_potential: "Population estimate used as a revenue-potential proxy.",
  average_order_value: "Average value of a QuickBite order in the city.",
  contribution_margin: "Computed gross margin from real orders data.",
  competition_intensity: "Number of competitor records (demo + imported) per city. Lower is better.",
  delivery_cost: "Estimated delivery cost per order. Lower is better.",
};

export const FACTOR_SOURCE: Record<string, string> = {
  demand_potential: "City population_estimate (seeded demo figure)",
  order_growth: "City order_growth_rate (seeded demo figure)",
  revenue_potential: "City population_estimate used as a revenue-potential proxy",
  average_order_value: "City average_order_value (seeded demo figure)",
  contribution_margin: "Computed from orders/order_item/delivery (real, per-city gross margin)",
  competition_intensity: "Count of seeded competitor records + user-imported competitors per city",
  delivery_cost: "City estimated_delivery_cost_per_order (seeded demo figure)",
};
