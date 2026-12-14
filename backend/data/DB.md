# VentureX Database Documentation

> SYNTHETIC DEMO DATA. This dataset is generated for demonstration and
> analytics prototyping only. It does not represent real customers, orders,
> payments, or competitors.

## Database location

- SQLite file: `venturex/backend/data/venturex.db`
- Working directory when using the CLI: `venturex/backend`

## Schema summary

All tables are created with `id` as an internal surrogate key. Most business
relationships, however, are enforced using natural keys (for example
`customer.customer_id`, `orders.order_id`, `discount.discount_id`) because the
demo schema stores those identifiers directly.

### Core business tables

- `city`
  - One row per demo city (Hyderabad, Bengaluru, Mumbai, Pune, Chennai,
    Delhi, Kolkata, Jaipur, Ahmedabad, Lucknow).
  - Primary key: `id`
  - Business key: `city_id`
  - Referenced by: `customer.city_id`, `orders.city_id`,
    `competitor.city_id`, `marketing_campaign.city_id`

- `customer`
  - One row per demo customer (500 rows).
  - Primary key: `id`
  - Business key: `customer_id`
  - Foreign keys: `city_id` → `city.id`
  - Referenced by: `orders.customer_id`

- `product`
  - One row per demo product (62 rows).
  - Primary key: `id`
  - Business key: `product_id`
  - Referenced by: `order_item.product_id`

- `orders`
  - One row per demo order (2000 rows).
  - Primary key: `id`
  - Business key: `order_id`
  - Foreign keys:
    - `customer_id` → `customer.customer_id`
    - `city_id` → `city.id`
    - `discount_id` → `discount.discount_id`
  - Referenced by: `order_item.order_id`, `payment.order_id`,
    `delivery.order_id`, `discount_usage.order_id`, `campaign_usage.order_id`

- `order_item`
  - Line items inside each order (3989 rows).
  - Primary key: `id`
  - Foreign keys:
    - `order_id` → `orders.order_id`
    - `product_id` → `product.product_id`

- `payment`
  - One payment per completed order (1361 rows).
  - Primary key: `id`
  - Business key: `payment_id`
  - Foreign key: `order_id` → `orders.order_id`

- `delivery`
  - One delivery record per completed order (1361 rows).
  - Primary key: `id`
  - Business key: `delivery_id`
  - Foreign key: `order_id` → `orders.order_id`

- `expense`
  - Monthly operating expenses by category (96 rows).
  - Primary key: `id`
  - Business key: `expense_id`

### Promotion and campaign tables

- `discount`
  - Discount campaigns used in orders (8 rows).
  - Primary key: `id`
  - Business key: `discount_id`
  - Referenced by: `orders.discount_id`, `discount_usage.discount_id`

- `discount_usage`
  - Order-level discount application records (613 rows).
  - Primary key: `id`
  - Foreign keys:
    - `order_id` → `orders.order_id`
    - `discount_id` → `discount.discount_id`

- `marketing_campaign`
  - Marketing campaigns (20 rows).
  - Primary key: `id`
  - Business key: `campaign_id`
  - Optional foreign key: `city_id` → `city.id`
  - Referenced by: `campaign_usage.campaign_id`

- `campaign_usage`
  - Attribution of orders to marketing campaigns (106 rows).
  - Primary key: `id`
  - Foreign keys:
    - `order_id` → `orders.order_id`
    - `campaign_id` → `marketing_campaign.campaign_id`

### Competitive intelligence table

- `competitor`
  - Estimated competitor presence by city (20 rows).
  - Primary key: `id`
  - Business key: `competitor_id`
  - Foreign key: `city_id` → `city.id`

## Relationship model

- Customers belong to cities.
- Orders belong to a customer, a city, and optionally a discount.
- Order items belong to orders and products.
- Payments and deliveries belong to orders.
- Discount usages belong to an order and a discount.
- Campaign usage rows belong to an order and a marketing campaign.
- Competitors and optional marketing campaigns belong to cities.

## Regeneration commands

From `venturex/backend`:

```bash
# Create or verify schema and seed only if the database is empty
python3 -m app.database.init_db init

# Delete and regenerate the demo database from scratch
python3 -m app.database.init_db reset

# Run data quality checks and write a report
python3 -m app.database.init_db validate
```

## Output artefacts

- Validated CSV exports: `venturex/backend/data/processed/*.csv`
- Native database exports: `venturex/backend/data/raw/*.csv`
- Data quality report: `venturex/backend/data/reports/data_quality_report.txt`
