// App constants.

export const API_BASE = "/api";

export const DEMO_BANNER =
  "All data shown is DEMO DATA — synthetic and for demonstration purposes only.";

// Columns expected by the data import validator.
export const EXPECTED_COLUMNS = {
  customers: [
    "customer_id",
    "name",
    "email",
    "city_id",
    "signup_date",
  ],
  orders: [
    "order_id",
    "customer_id",
    "city_id",
    "order_date",
    "order_value",
    "status",
  ],
  products: [
    "product_id",
    "name",
    "category",
    "price",
    "cost",
  ],
  payments: [
    "payment_id",
    "order_id",
    "amount",
    "method",
  ],
  discounts: [
    "discount_id",
    "campaign_name",
    "discount_type",
    "value",
    "start_date",
    "end_date",
  ],
  deliveries: [
    "delivery_id",
    "order_id",
    "delivery_fee",
    "delivery_cost",
    "delivery_time_minutes",
  ],
  expenses: [
    "expense_id",
    "category",
    "amount",
    "expense_date",
  ],
  competitors: [
    "competitor_id",
    "city_id",
    "name",
    "estimated_market_share",
    "estimated_customers",
    "estimated_revenue",
  ],
  cities: [
    "city_id",
    "name",
    "state",
    "population_estimate",
    "estimated_delivery_cost_per_order",
  ],
};

// Help text for each importable dataset.
export const DATASET_HELP: Record<string, string> = {
  customers:
    "Each row = one customer. customer_id must be unique. city_id links to the Cities dataset.",
  orders:
    "Each row = one order. customer_id and city_id link to Customers and Cities. order_date should be ISO (YYYY-MM-DD HH:MM:SS or YYYY-MM-DD).",
  products:
    "Each row = one product. price and cost must be non-negative numbers.",
  payments:
    "One payment per order. order_id must match an existing order.",
  discounts:
    "Each row = one discount campaign. start_date should be ISO. value is percent or fixed amount depending on discount_type.",
  deliveries:
    "One delivery per order. delivery_cost is the actual cost to QuickBite.",
  expenses:
    "Operating expenses by category. expense_date should be ISO date.",
  competitors:
    "Competitor estimates per city. All values are DEMO estimates.",
  cities:
    "Each row = one city. population_estimate and estimated_delivery_cost_per_order are DEMO inputs for expansion scoring.",
};
