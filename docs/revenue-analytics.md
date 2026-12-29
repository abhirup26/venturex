# Revenue Analytics (Part 5)

The revenue module reads the existing VentureX SQLite database and reuses the
Part 3 order scope. No dashboard figure is hardcoded and no existing module is
rewritten.

## Definitions and revenue basis

- **Net revenue** = `SUM(orders.order_value)` for rows where
  `orders.status = 'completed'` and `orders.is_return = 0`.
  `order_value` is the post-discount amount actually charged, so joining order
  items, payments or deliveries can never duplicate an order.
- **Completed orders** = `COUNT(DISTINCT orders.order_id)` under the same scope.
- **Gross sales** = net revenue + discounts recorded on the same scoped orders.
- **Discounts** = `SUM(discount_usage.discount_applied)` for the scoped orders, joined on
  `discount_usage.order_id`. The `orders` table has no discount amount column; the discount
  is recorded once per discount usage row.
- **Returned orders** are excluded from net revenue entirely. Their count and
  order value are reported separately as `excluded_returns`; they are not netted
  into revenue.
- **Cancelled orders** are excluded because they never enter the completed scope.
- **Category revenue** = `SUM(order_item.line_value)` joined to the scoped orders.
  It is item-level, so it is labelled separately and is never added to
  order-level net revenue.
- **Gross profit / margin** come from item level: `order_item.line_value` minus
  `order_item.line_cost`. `order_item.unit_cost` and `product.cost` are the per-unit
  cost sources. Missing costs are never treated as zero; category and monthly
  margins are returned as `null` when a cost cannot be resolved.

## Filters

All endpoints accept `start_date`, `end_date`, `city_id`, `category` and
`order_status` (default `completed`). The category filter restricts orders to
those containing at least one item in that category while order-level revenue is
still counted once per order. The UI exposes a status selector for investigation
and warns when it is not `completed`.

## Formulas

| Metric | Formula |
| --- | --- |
| Total revenue | `SUM(order_value)` over completed, non-returned orders |
| AOV | `total revenue / completed orders` |
| Revenue growth | `(current revenue − previous equal-length window revenue) / previous revenue × 100`; `null` when previous revenue is 0 or missing |
| Revenue per customer | `total revenue / COUNT(DISTINCT customer_id)` |
| Revenue per city | `total revenue / COUNT(DISTINCT city_id)` |
| Highest month | month with the largest `SUM(order_value)`; `null` when all months are zero |
| Weekly revenue | grouped by `date(order_date, '-' || strftime('%w', order_date) || ' days')` (Sunday start); partial edge weeks are flagged |
| MoM growth | `(month revenue − previous calendar month revenue) / previous month revenue × 100`; `null` when previous month revenue is 0 or missing |
| YoY growth | same formula against the same month one year earlier; `null` when that month is missing or zero |
| Weekday | grouped by `strftime('%w', order_date)`, mapped Monday-first |
| Weekend vs weekday | `(weekend revenue per calendar day − weekday revenue per calendar day) / weekday revenue per calendar day × 100` |
| Hour | grouped by `strftime('%H', order_date)`; hours with no orders are kept as zero |
| Category share | `category item revenue / total item revenue × 100` |
| Category share change | current share − previous-window share, in percentage points |
| Average selling value | `category item revenue / units sold` |

Growth is never estimated when a comparison period has no revenue. Partial
months are flagged and excluded from "strongest/weakest full month" statements.

## Endpoints

```
GET /api/revenue/summary
GET /api/revenue/daily
GET /api/revenue/weekly
GET /api/revenue/monthly
GET /api/revenue/growth
GET /api/revenue/by-city
GET /api/revenue/by-category
GET /api/revenue/by-category/trend
GET /api/revenue/by-weekday
GET /api/revenue/by-hour
GET /api/revenue/insights
GET /api/revenue/export        # CSV report
```

All JSON endpoints use the standard `{success, data, filters, meta}` envelope.
The export returns `text/csv` with a filtered filename and uses the same service
functions as the JSON endpoints.

## Insights

Insights are generated from the filtered response values. Each contains an
observation, the supporting metric, an interpretation and a suggested action.
Rules that cannot be evaluated (for example, no prior period) are skipped rather
than filled with static or estimated text.
