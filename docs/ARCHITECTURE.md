# VentureX — System Architecture

Documentation for the VentureX business-intelligence platform: how a database row becomes a
dashboard KPI and a downloadable report.

Contents
1. [High-level architecture](#1-high-level-architecture)
2. [Frontend architecture](#2-frontend-architecture)
3. [Backend architecture](#3-backend-architecture)
4. [Database relationships](#4-database-relationships)
5. [Analytics pipeline](#5-analytics-pipeline)
6. [Recommendation engine](#6-recommendation-engine)
7. [Report generation workflow](#7-report-generation-workflow)
8. [End-to-end data flow](#8-end-to-end-data-flow)
9. [Design decisions and trade-offs](#9-design-decisions-and-trade-offs)

---

## 1. High-level architecture

```mermaid
flowchart TB
    subgraph Browser["Browser — React 18 + TypeScript"]
        UI["Pages & layouts<br/>(10 pages + not-found)"]
        HOOKS["Data hooks<br/>useDashboardData, useRevenueData,<br/>useCustomerIntel, useReports …"]
        API["Axios client<br/>API_BASE_URL + retry interceptor"]
        CHARTS["Recharts visualisations"]
        UI --> HOOKS --> API
        UI --> CHARTS
    end

    subgraph Server["FastAPI application — Python 3.9+"]
        CORS["CORS + error envelope<br/>app/main.py"]
        ROUTES["Routers<br/>overview, revenue, customers, products,<br/>marketing, finance, cities, expansion,<br/>market, recommendations, reports, data"]
        SCHEMAS["Pydantic schemas<br/>validation & response shape"]
        SERVICES["Domain services<br/>KPI, RFM, profitability, scoring,<br/>recommendation rules, report builders"]
        SCOPE["Analytics core<br/>filters.py · scope.py · analytics/*.py<br/>(accounting rules, order scope)"]
        EXPORT["Exporters<br/>ReportLab PDF · openpyxl XLSX · csv · json"]
        CORS --> ROUTES --> SCHEMAS --> SERVICES --> SCOPE
        SERVICES --> EXPORT
    end

    subgraph Data["Persistence"]
        ORM["SQLAlchemy 2.0<br/>ORM models + Core queries"]
        DB[("SQLite<br/>backend/data/venturex.db<br/>17 tables")]
        FILES["backend/reports/<br/>generated files"]
        ORM --> DB
    end

    API -->|"HTTP /api/*, JSON envelope"| CORS
    SCOPE --> ORM
    EXPORT --> FILES
    FILES -->|"GET /api/reports/download/{id}"| API
```

**Runtime shape:** one Node/Vite dev server (static React bundle) and one Uvicorn process.
There is no queue, cache or external service — everything is computed on request from SQLite.

---

## 2. Frontend architecture

```
frontend/src/
├── main.tsx / App.tsx        App shell, error boundary, global filters provider
├── router.tsx                Route table (10 pages + not-found)
├── layouts/Layout.tsx        Sidebar (10 nav items) + topbar + content area
├── lib/navigation.ts         NAV_ITEMS — single source of truth for nav & page titles
├── lib/format.ts             INR (₹) currency, percentage and number formatters
├── pages/                    One component per analytics module + Reports + Settings
├── components/               KPI cards, tables, filters, empty/error/loading states
├── charts/                   Recharts wrappers with shared axis/tooltip styling
├── hooks/                    useDashboardData, useRevenueData, useCustomerIntel,
│                             useProductIntel, useMarketingIntel, useMarketData,
│                             useRecommendations, useReports
├── services/                 api.ts (Axios) + one module per API group
└── types/                    TypeScript interfaces mirroring API payloads
```

**Layer rules**
- Components never call `axios` directly; all network access goes through `services/`.
- Hooks own loading / error / empty state and pass typed data to pages.
- Global date + city filters live in one provider; hooks re-fetch when they change.
- `api.ts` normalises `VITE_API_BASE_URL` (accepts host or host + `/api`), retries GETs on
  gateway failures (502/503/504 and proxy-style empty 500s), and converts transport failures
  into one readable "cannot reach the API" message instead of leaking Axios internals.

**Trade-off:** no Redux/React Query. Data volumes per page are small (aggregated metrics, at
most a few hundred rows), and every page owns its own request, so a cache layer would add
complexity without a measurable gain.

---

## 3. Backend architecture

```
backend/app/
├── main.py            FastAPI app: CORS, exception handlers, router registration, /api prefix
├── core/config.py     pydantic-settings, VENTUREX_ env prefix, CORS list, DB URL, page limits
├── api/deps.py        get_db dependency (session per request)
├── database/
│   ├── sa_models.py   17 SQLAlchemy models, one per table
│   ├── session.py     engine/session factory, SQLite pragmas
│   ├── init_db.py     schema creation
│   └── seed.py        idempotent synthetic QuickBite data generation
├── routes/            12 domain routers (+ health) — thin: parse, call service, wrap envelope
├── schemas/           Pydantic models for requests/responses
├── services/          one service per domain; all business logic lives here
└── analytics/         reusable query + metric building blocks
```

**Request contract**

```
GET /api/revenue/summary?start_date=…&end_date=…&city_id=…
    → routes/revenue.py  (parse & validate query params)
    → services/filters.py (Filters dataclass, status/date validation)
    → services/revenue_service.summary(db, filters)
         → analytics/queries.revenue_series(...) → services/scope.py accounting rules
    → {"success": true, "data": {...}, "filters": {...}, "meta": {"period": …}}
```

**Error contract** — every uncaught exception is converted by `main.py` handlers into
`{"success": false, "error": {"code", "message"}}`; user-input problems return 400/404/422
with a message safe to show in the UI, never a stack trace.

**Why services are separate from routes:** the report engine, the recommendation engine and
the REST API must all use identical metric definitions. They call the same service functions,
which is what makes a dashboard number and an exported PDF number provably equal.

---

## 4. Database relationships

```mermaid
erDiagram
    CITY ||--o{ CUSTOMER : "has"
    CITY ||--o{ ORDERS : "receives"
    CITY ||--o{ COMPETITOR : "hosts"
    CITY ||--o{ MARKETING_CAMPAIGN : "runs"
    CUSTOMER ||--o{ ORDERS : "places"
    ORDERS ||--o{ ORDER_ITEM : "contains"
    ORDERS ||--o| PAYMENT : "paid_by"
    ORDERS ||--o| DELIVERY : "fulfilled_by"
    ORDERS ||--o| DISCOUNT_USAGE : "discounted_by"
    ORDERS ||--o| CAMPAIGN_USAGE : "credited_to_campaign"
    PRODUCT ||--o{ ORDER_ITEM : "sold_as"
    DISCOUNT ||--o{ DISCOUNT_USAGE : "used_in"
    MARKETING_CAMPAIGN ||--o{ CAMPAIGN_USAGE : "credited_with"
    RECOMMENDATION ||--o{ RECOMMENDATION_NOTE : "has"

    CITY {
        int id PK
        string city_id
        string name
        string state
        int population_estimate
        int has_quickbite_center
    }
    CUSTOMER {
        int id PK
        string customer_id
        int city_id FK
        string signup_date
        string segment
        float lifetime_value
    }
    ORDERS {
        int id PK
        string order_id
        string customer_id FK
        int city_id FK
        string discount_id FK
        string order_date
        string status
        float order_value
        int is_return
    }
    ORDER_ITEM {
        int id PK
        string order_id FK
        string product_id FK
        int quantity
        float unit_price
        float unit_cost
        float line_cost
    }
    PRODUCT {
        int id PK
        string product_id
        string name
        string category
        float price
        float cost
    }
    MARKETING_CAMPAIGN {
        int id PK
        string campaign_id
        int city_id FK
        string name
        string channel
        float budget_inr
        float spend_inr
    }
    DISCOUNT {
        int id PK
        string discount_id
        string discount_type
        float value
        string campaign_name
    }
    DISCOUNT_USAGE {
        int id PK
        string order_id FK
        string discount_id FK
        float discount_applied
    }
    CAMPAIGN_USAGE {
        int id PK
        string order_id FK
        string campaign_id FK
        float conversion_value
    }
    PAYMENT {
        int id PK
        string payment_id
        string order_id FK
        float amount
        string method
    }
    DELIVERY {
        int id PK
        string delivery_id
        string order_id FK
        float delivery_fee
        float delivery_cost
    }
    EXPENSE {
        int id PK
        string expense_id
        string category
        float amount
        string expense_date
    }
    COMPETITOR {
        int id PK
        string competitor_id
        int city_id FK
        string name
        float estimated_market_share
    }
    RECOMMENDATION {
        int id PK
        string title
        string category
        string priority
        string status
        string owner
    }
    RECOMMENDATION_NOTE {
        int id PK
        int recommendation_id
        string author
        string note
    }
```

`expense`, `market_research` and `imported_competitor` store a `city_id` value but declare no
foreign key. `recommendation_note` links to a recommendation by `recommendation_id` only. The
diagram above shows the declared keys; the full column list is in the
[root README](../README.md#8-database-schema-overview).

**Indexes.** The seeded file has only primary keys and a unique index on each business key
(`city.city_id`, `customer.customer_id`, `orders.order_id`, `payment.order_id`, and so on).
It has no indexes on the filter columns (`orders.status`, `orders.is_return`,
`orders.order_date`, `orders.city_id`), so those scans are sequential. Adding a composite index
is a plan, not a measured change.

**Grain discipline (the anti-double-counting rule).** `orders` is order-grain, `order_item`
is line-item grain. Any query that needs both aggregates items to order level first, or
aggregates order-level metrics from `orders` alone, so a one-to-many join can never multiply a
transaction value. `services/scope.py` centralises the order scope (`status = 'completed'`,
`is_return = 0`, optional city/category/segment) so no module re-implements it.

---

## 5. Analytics pipeline

```mermaid
flowchart LR
    A["Filter request<br/>start, end, city, category,<br/>segment, order_status"] --> B["Filters validation<br/>parse dates · validate range<br/>canonical status/city/category/segment"]
    B --> C{"Window has data?"}
    C -- no --> D["Inherit the latest available<br/>window (comparison window starts<br/>before it) — surfaced as a warning"]
    C -- yes --> E["Build order scope<br/>subquery: completed, non-returned"]
    D --> E
    E --> F["Metrics layer"]
    F --> F1["Revenue = Σ order_value"]
    F --> F2["Discounts = Σ discount_usage.discount_applied"]
    F --> F3["COGS = Σ order_item.line_cost"]
    F --> F4["Gross profit = revenue − COGS"]
    F --> F5["Contribution = gross profit − delivery cost"]
    F --> F6["AOV = revenue / orders"]
    E --> G["Segmentation (RFM)"]
    G --> G1["R, F, M computed per customer<br/>from orders in scope"]
    G1 --> G2["Quantile scoring → segments<br/>Champions … Lost"]
    F --> H["Growth comparison<br/>equal-length previous window,<br/>or window halves if no prior data"]
    F6 --> I["Insights strings<br/>(rule-based, from computed values)"]
    G2 --> I
    H --> I
    I --> J["API JSON envelope"]
    J --> K["React charts / KPI cards"]
    J --> L["Report builders"]
```

**Calculation rules actually implemented**
- Revenue counts only `status = 'completed'` and `is_return = 0`.
- `order_value` is already net of discount; discounts are reported as a separate spend figure
  from `discount_usage.discount_applied`.
- Refunded/returned orders are excluded from revenue and reported in the finance bridge.
- COGS from `order_item.line_cost`; a missing line cost is treated as *unknown*, and the
  finance module reports expense/profit figures as unavailable rather than assuming zero.
- Operating expenses only exist for months covered by `expense` rows; outside that coverage,
  net profit is `null` with an explanatory warning.
- Market opportunity score is a weighted sum of normalised inputs (demand, growth, AOV,
  inverse competition, inverse delivery cost, profitability) with user-adjustable weights.
  It is a transparent model output, not market research.

---

## 6. Recommendation engine

```mermaid
flowchart TB
    S["Recommendation service<br/>services/recommendation_service.py"] --> A1["Revenue rules<br/>growth, AOV, discount dependence,<br/>city mix, seasonality"]
    S --> A2["Customer rules<br/>at-risk share, churn proxy,<br/>segment revenue concentration, retention"]
    S --> A3["Product rules<br/>low performers, margin mix,<br/>category decline, price bands"]
    S --> A4["Marketing rules<br/>ROI, discount depth, campaign overlap"]
    S --> A5["Finance rules<br/>margin, expense ratio, break-even,<br/>city profitability"]
    S --> A6["Expansion rules<br/>opportunity score, competition,<br/>investment vs break-even"]
    A1 & A2 & A3 & A4 & A5 & A6 --> E["Evidence object<br/>{metric, value, threshold, period}"]
    E --> P{"Priority scoring<br/>impact × confidence × urgency"}
    P --> R["Recommendation<br/>title · problem · evidence · impact ·<br/>action · priority · category"]
    R --> API["GET /api/recommendations"]
    R --> STATE["recommendation<br/>(status, owner, notes)"]
    API --> UI["Recommendations page<br/>filters by priority/category"]
```

Each rule is a pure function of computed metrics: it fires only when its threshold is crossed
in the current filter window, and it attaches the numbers that triggered it. Nothing is
hardcoded, and the same rules feed the Recommendations report template.

---

## 7. Report generation workflow

```mermaid
sequenceDiagram
    participant U as User (Reports page)
    participant API as FastAPI /api/reports
    participant S as reports_service
    participant D as Domain services
    participant G as Generator (PDF/XLSX/CSV/JSON)
    participant FS as backend/reports/

    U->>API: POST /api/reports/preview {report_type, format, filters}
    API->>S: generate_preview(...)
    S->>D: overview/revenue/customer/product/... summary()
    D-->>S: metrics (same functions the dashboard uses)
    S-->>API: {sections, kpis, executive_summary, warnings, methodology}
    API-->>U: preview JSON (no file created)

    U->>API: POST /api/reports/generate {report_type, format, filters}
    API->>S: generate_report(...)
    S->>S: build preview once
    S->>G: _generate_pdf | _generate_excel | _generate_csv | _generate_json
    G->>FS: write venturex-{type}-{start}-to-{end}.{ext}
    S->>S: register report_id, size, filters in _report_history
    API-->>U: {report_id, filename, size, generated_at}

    U->>API: GET /api/reports/download/{report_id}
    API->>S: get_report_file(report_id)
    S-->>API: validated path under REPORTS_DIR
    API-->>U: file bytes + Content-Disposition
```

**Template set (8):** executive, revenue, customer, product, marketing, financial,
market_expansion, recommendations. **Format set (4):** pdf, xlsx, csv, json — 32 combinations,
all exercised by the report smoke test.

**Safety properties**
- The download endpoint never accepts a client-supplied path: it resolves a `report_id` from
  the in-memory registry to a server-side path, so `../` traversal has nothing to act on.
- Generated filenames are built from a validated report type and ISO dates only.
- Excel export skips table styling when a section has duplicate header labels, because Excel
  rejects duplicate table headers — the file stays openable instead of prompting a repair.
- Every format carries the `SYNTHETIC DEMO DATA` label and the methodology notes.

---

## 8. End-to-end data flow

1. **Seed.** `python -m app.database.init_db init` creates 13 tables with sqlite3 and inserts
   cities, products, customers, orders, order items, payments, deliveries, campaigns,
   discounts, expenses and competitor estimates with internally consistent keys and dates.
   App startup then runs `Base.metadata.create_all` from `sa_models.py`, which adds the four
   remaining tables: `market_research`, `imported_competitor`, `recommendation` and
   `recommendation_note`. Together that is the 17-table schema.
2. **Scope.** A user filter (date range, city, category, segment, status) is validated by
   `services/filters.py`; `services/scope.py` turns it into the order-scope subquery that every
   module reuses.
3. **Compute.** `analytics/*` and the domain services aggregate from that scope: revenue series,
   RFM scores, product margins, expense coverage, opportunity scores.
4. **Shape.** Routers wrap the result in `{success, data, filters, meta}` and Pydantic validates
   the payload that leaves the process.
5. **Fetch.** React hooks call `services/*` → Axios → `/api/*`; a cancelled or failed request
   becomes a typed error state, not a blank screen.
6. **Render.** Pages map the payload onto KPI cards, Recharts series and tables, using one
   shared INR/percent formatter so units never drift between pages.
7. **Export.** The same service functions are called again by the report builders, so the PDF a
   manager forwards contains exactly the numbers the analyst saw on screen.

---

## 9. Design decisions and trade-offs

| Decision | Why | Cost |
|---|---|---|
| SQLite over PostgreSQL | zero setup, single-file demo, easy to reseed | single writer; PG migration documented, not executed |
| Services own metric definitions | dashboard ≡ API ≡ report | some vertical duplication avoided, but services are large files |
| No auth | trusted single-user demo, per Part 12 scope | not multi-tenant |
| In-memory report registry | no extra table, files still on disk | history resets on backend restart |
| Rule-based recommendations | explainable, auditable, no training data needed | no learned ranking |
| Rule-based churn proxy & historical CLV | honest with transactional data only | explicitly not predictive |
| No React Query/Redux | small aggregated payloads per page | each page refetches on filter change |

All limitations are repeated in the root [README](../README.md#16-limitations).
