# VentureX — Business Growth, Market Intelligence & Expansion Strategy Platform

> A business-intelligence and strategy-analytics platform built for **QuickBite**, a fictional Indian food-delivery company.
> React + TypeScript frontend · FastAPI + SQLAlchemy backend · SQLite analytics warehouse

---

## 1. Project Title

**VentureX — Business Growth, Market Intelligence & Expansion Strategy Platform**

Repository name: `venturex-business-intelligence-platform`

---

## 2. Project Overview

VentureX turns raw transactional records of a food-delivery business — orders, order
items, customers, products, cities, campaigns, expenses and competitor estimates — into
decision-ready analysis. It combines an analytics warehouse, a KPI layer, a rule-based
business-recommendation engine and an eight-template reporting engine behind a single
React business-intelligence dashboard.

The platform is deliberately end-to-end: the same metric definitions power the dashboard
KPI cards, the chart series, the recommendation engine and the exported PDF/Excel/CSV/JSON
reports, so a number on screen and the same number in a board pack cannot disagree.

> **All QuickBite data is synthetic demonstration data.** It is internally consistent and
> realistically distributed, but it is not real market data and every API response and
> export is labelled `SYNTHETIC DEMO DATA`.

---

## 3. Business Problem

A multi-city food-delivery operator generates enormous transactional volume but poor
decision velocity. Typical symptoms VentureX addresses:

- **Fragmented reporting.** Revenue, customer, product, marketing and finance numbers live
  in different spreadsheets with different definitions, so meetings are spent reconciling
  rather than deciding.
- **Growth without profit visibility.** Discounts and campaigns lift order counts while
  contribution margin erodes; nobody can attribute the lift per campaign.
- **Customer churn discovered late.** Without RFM segmentation, high-value customers are
  classified as "active" simply because they ordered once in the period.
- **Expansion decided by intuition.** New-city decisions rest on population and gut feel
  instead of demand, competition, delivery cost and profitability signals.
- **Insight that never becomes action.** Analysts produce charts; nobody converts them into
  prioritised, owned, measurable recommendations.

VentureX compresses that loop: **data → consistent metrics → diagnosis → prioritised action
→ exported report**.

---

## 4. Project Objectives

1. Build one analytics model of the business with a single, documented definition per metric.
2. Expose that model through a versioned REST API and a paginated, filterable dashboard.
3. Implement transparent segmentation (RFM), profitability and market-opportunity scoring.
4. Generate business recommendations programmatically from the data, each with evidence,
   impact, action and priority.
5. Deliver consultant-grade reports in PDF, Excel, CSV and JSON from the same metric layer.
6. Keep the whole stack runnable on a laptop (8 GB RAM) with free, open-source tooling.
7. Demonstrate employable skills: SQL/database design, Python analytics, API engineering,
   dashboard development and business strategy.

---

## 5. Key Features

### 5.1 Executive Overview
Revenue, orders, AOV, gross profit, contribution margin, active customers, retention and
growth KPI cards; monthly revenue trend; revenue by city and category; new vs returning
customers; revenue-vs-profit view; plain-language business insights. All charts respect the
global date and city filters.

### 5.2 Revenue Analytics
Daily / weekly / monthly revenue series, growth and period comparison, revenue by weekday
and hour (peak-period detection), revenue by city and category with category trends, and a
CSV export of the filtered series.

### 5.3 Customer Intelligence
RFM scoring (recency, frequency, monetary) into Champions, Loyal Customers, Potential
Loyalists, New Customers, At Risk and Lost; segment distribution and revenue share; repeat
purchase rate; retention; cohort retention; historical CLV; rule-based churn-risk proxy;
top customers; paginated customer directory.

### 5.4 Product Performance
Catalogue and per-product performance, revenue and margin by category, units sold,
price-band classification, demand trends, low-performer detection and profitability ranking.

### 5.5 Marketing & Discounts
Discount spend, discounted-order share, AOV with vs without discounts, campaign table,
campaign performance, ROI where attributed revenue exists, and segment-level campaign reach.

### 5.6 Financial Analysis
Gross sales → discounts → refunds → net revenue → COGS → gross profit → operating expenses
→ net profit; contribution profit and margin; city profitability; expense mix; break-even
analysis; what-if scenario endpoint; expense-coverage warning when expense records do not
cover the selected period.

### 5.7 Market Expansion
City comparison on demand, order growth, AOV, competition, delivery cost and profitability;
a transparent weighted opportunity score with adjustable weights; ranked recommendations
with reasons, risks, estimated investment and expected break-even where inputs exist.
Scores are model outputs, **not** verified market research.

### 5.8 Business Recommendations Engine
30+ data-driven rules across revenue, customers, products, marketing, finance and expansion.
Each recommendation carries a category, priority, evidence, business impact, recommended
action and expected outcome, and can be generated, triaged (status), assigned and annotated.

### 5.9 Reports & Export
Eight report templates — Executive, Revenue, Customer, Product, Marketing, Financial, Market
Expansion, Recommendations — each in four formats: **PDF** (ReportLab), **Excel** (openpyxl,
multi-sheet with summary, section tables, methodology), **CSV** and **JSON**. Includes a
preview endpoint, download by report ID, generation history, deletion, and a structured
`export-data` endpoint for raw analytical tables.

### 5.10 Data Management
CSV/Excel upload with validation (required columns, missing values, duplicates), a data
quality report, a cleaning endpoint with report, and import status tracking.

### 5.11 Settings
Read-only environment/introspection screen describing data source, filters and platform
status — no destructive global actions.

---

## 6. Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript 5.7, Vite 6, React Router 6, Tailwind CSS 3.4, Recharts 2.15, Lucide React, Axios |
| Backend | Python 3.9+, FastAPI 0.115, Uvicorn, Pydantic v2 / pydantic-settings |
| Data access | SQLAlchemy 2.0 ORM + Core, SQLite (PostgreSQL-compatible URLs) |
| Analytics | pandas 2.1, NumPy 1.26, scikit-learn 1.5 (RFM/quantile scoring support) |
| Reporting | ReportLab 4.2 (PDF), openpyxl 3.1 (Excel), stdlib csv/json |
| Testing | pytest 8.3 (225 tests), httpx + FastAPI TestClient; TypeScript `tsc --noEmit` |
| Tooling | `dev.sh` one-command dev stack; Vite proxy `/api` → `127.0.0.1:8000` |

No paid services, no external API keys and no cloud dependency are required to run the demo.

---

## 7. System Architecture

```
Browser (React + TypeScript + Recharts)
   │  Axios · /api/* · VITE_API_BASE_URL or Vite proxy
   ▼
FastAPI application  (app/main.py, /api prefix, CORS, JSON error envelope)
   │
   ├── routers      routes/{overview,revenue,customers,products,marketing,
   │                        finance,cities,expansion,market,recommendations,
   │                        reports,data}.py
   ├── schemas      Pydantic request/response models
   └── services     overview/revenue/customer/product/finance/marketing/
                    city/market/recommendation/reports/data services
          │
          ├── analytics/   queries.py, financials.py, metrics.py, rfm.py,
          │                customers.py, revenue_advanced.py
          ├── services/    filters.py, scope.py  (accounting rules + order scope)
          └── database     sa_models.py (17 mapped tables), session.py, seed.py
                 │
                 ▼
            SQLite  backend/data/venturex.db
```

A detailed diagram, data-flow narrative and module table live in
**[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**. Portfolio and interview material
(summary, resume bullets, 25 technical Q&A, 10 business cases, demo script) is in
**[docs/PORTFOLIO.md](docs/PORTFOLIO.md)**.

### Data flow in one line

`SQLite tables → scope/accounting rules (completed, non-returned orders) → analytics
queries & services → Pydantic-shaped JSON → Axios hooks → React pages/charts`, with the
same services feeding the ReportLab/openpyxl exporters.

---

## 8. Database Schema Overview

The seeded SQLite file has **17 tables**. Table names are mostly singular in the file;
`orders` is the exception. Each table has an integer `id` primary key. Most tables also have
a `UNIQUE` business key (`city_id`, `customer_id`, `order_id`, …); `order_item`,
`market_research`, `imported_competitor` and `recommendation_note` do not. The seed turns
on `PRAGMA foreign_keys=ON`, so declared foreign keys are checked while data is written.
The file declares no other indexes.

| Table | Grain | Key columns |
|---|---|---|
| `city` | one row per city | `city_id` (business key), `name`, `state`, `population_estimate`, `existing_quickbite_customers`, `existing_quickbite_orders`, `average_order_value`, `order_growth_rate`, `estimated_delivery_cost_per_order`, `estimated_profitability`, `has_quickbite_center` |
| `customer` | one row per customer | `customer_id`, `name`, `email`, `city_id` → `city.id`, `signup_date`, `segment`, `rfm_recency`, `rfm_frequency`, `rfm_monetary`, `lifetime_value`, `churn_risk`, `is_active` |
| `product` | one row per menu item | `product_id`, `name`, `category`, `subcategory`, `price`, `cost`, `is_active` |
| `orders` | one row per order | `order_id`, `customer_id` → `customer`, `city_id` → `city.id`, `discount_id` → `discount`, `order_date`, `order_value`, `status`, `is_return` |
| `order_item` | one row per line item | `order_id` → `orders`, `product_id` → `product`, `quantity`, `unit_price`, `unit_cost`, `line_value`, `line_cost` |
| `payment` | one row per order | `payment_id`, `order_id` (unique) → `orders`, `amount`, `method`, `status` |
| `delivery` | one row per order | `delivery_id`, `order_id` (unique) → `orders`, `delivery_fee`, `delivery_cost`, `delivery_time_minutes`, `delivery_status` |
| `discount` | one row per discount offer | `discount_id`, `campaign_name`, `discount_type`, `value`, `start_date`, `end_date`, `usage_limit`, `used_count`, `total_discount_given`, `total_revenue_with_discount`, `is_active` |
| `discount_usage` | one row per order that used a discount | `order_id` (unique) → `orders`, `discount_id` → `discount`, `discount_applied`, `order_value_before`, `order_value_after` |
| `marketing_campaign` | one row per campaign | `campaign_id`, `name`, `channel`, `city_id` → `city.id`, `start_date`, `end_date`, `budget_inr`, `spend_inr`, `impressions`, `clicks`, `conversions`, `acquired_customers`, `total_revenue_attributed`, `total_discount_cost`, `is_active` |
| `campaign_usage` | one row per order attributed to a campaign | `order_id` (unique) → `orders`, `campaign_id` → `marketing_campaign`, `conversion_value` |
| `expense` | one row per recorded expense | `expense_id`, `category`, `amount`, `expense_date`, `description`, `is_fixed` |
| `competitor` | one row per competitor estimate | `competitor_id`, `city_id` → `city.id`, `name`, `estimated_market_share`, `estimated_customers`, `estimated_revenue`, `delivery_fee`, `estimated_rating`, `estimated_delivery_time`, `source` |
| `market_research` | one row per city research record | `city_id` → `city.id`, `estimated_market_size`, `population`, `target_customer_segment`, `avg_competitor_pricing`, `competitor_count`, `estimated_demand`, `source_name`, `research_date`, `measurement_unit`, `confidence_level` |
| `imported_competitor` | one row per imported competitor | `city_id` → `city.id`, `name`, `pricing_position`, `customer_rating`, `product_range`, `delivery_coverage`, `estimated_market_share`, `data_source`, `last_updated` |
| `recommendation` | one row per generated recommendation | `title`, `category`, `description`, `supporting_observation`, `business_impact`, `priority`, `confidence`, `suggested_action`, `expected_outcome`, `status`, `rule_name`, `impact_score`, `urgency_score`, `confidence_score`, `effort_score`, `overall_score`, `owner`, `notes` |
| `recommendation_note` | one row per note on a recommendation | `recommendation_id`, `author`, `note` |

**Relationships:** `city 1—N customer / orders / competitor / marketing_campaign /
market_research / imported_competitor`, `customer 1—N orders`, `orders 1—N order_item`,
`orders 1—1 payment / delivery / discount_usage / campaign_usage` (each of those tables has
a unique `order_id`), `product 1—N order_item`, `discount 1—N orders, discount_usage`,
`marketing_campaign 1—N campaign_usage`, `recommendation 1—N recommendation_note`.

`market_research` and `imported_competitor` hold figures uploaded through
`POST /api/market/import`. `recommendation` and `recommendation_note` store generated
recommendations, their status and their notes.

**Accounting rules enforced in `services/scope.py`:**
- Revenue counts **completed, non-returned** orders only; cancelled, pending and rejected
  orders never enter revenue.
- `order_value` is the post-discount amount charged; discounts are reported separately as
  spend, so revenue is never double-counted.
- COGS is summed from `order_item.line_cost`; a missing cost is treated as unknown, not zero.
- Aggregations join order-level and item-level tables through pre-aggregated subqueries, so a
  join can never multiply transaction values.

---

## 9. Module Descriptions

| Module | Responsibility |
|---|---|
| **Overview** | Executive KPI set, revenue trend, city/category performance, insight strings |
| **Revenue** | Time-series aggregation, growth comparison, weekday/hour peaks, city/category splits |
| **Customers** | Directory (paginated), summary, RFM segments, cohorts, CLV, churn-risk proxy |
| **Products** | Catalogue, performance, categories, profitability, classification, trends, low performers |
| **Marketing** | Campaigns, discount analysis, attributed revenue, ROI, segment reach |
| **Finance** | P&L bridge, profitability, expense mix, city profitability, break-even, scenarios |
| **Cities / Expansion** | City directory, comparison, weighted opportunity scoring, ranked expansion list |
| **Market Intelligence** | Market overview, competitor analysis, imported market data, expansion report |
| **Recommendations** | 30+ rules → prioritised recommendations; status, assignment, notes persistence |
| **Reports** | 8 templates × 4 formats, preview, download, history, delete, structured data export |
| **Data Management** | Upload validation, quality report, cleaning, import status |
| **Shared** | `filters.py` (validated filter object), `scope.py` (accounting rules), `dates.py` |

---

## 10. Screenshots

**The delivered `venturex-full-code.zip` contains no image files.** The zip is built with
`-x "*.png"`, so `screenshots/` is present but empty. PNG captures from the running
application exist only in the author's working copy, not in the zip.

Captures in the working copy (not shipped in the zip):

| Page | Folder | Files |
|---|---|---|
| Executive Overview | `screenshots/` | `overview-desktop.png` |
| Revenue Analytics | `screenshots/` | `revenue-desktop.png`, `revenue-top.png`, `revenue-full.png`, `revenue-analytics.png`, `revenue-analytics-final.png`, `revenue-analytics-complete.png` |
| Market Expansion | `frontend/screenshots/` | `market-expansion-overview.png`, `market-expansion-full.png` |
| Financial Analysis | `frontend/screenshots/` | `financial-analysis.png`, `financial-analysis-full.png`, `financial-analysis-insights.png`, `financial-analysis-scenario.png` |
| Full app (single capture) | repository root | `screenshot-part10.png`, `screenshot-part10-final.png`, `screenshot-all-parts-verified.png` |

No mockups or invented screenshots are included. If you need the images with the code, add
`-x "*.png"` removal to your own archive command, or open the working copy.

---

## 11. Installation Instructions

### Prerequisites
- Python 3.9+ (3.11/3.12 recommended)
- Node.js 18+ and npm
- macOS, Linux or Windows (bash for `dev.sh`)

### Backend

```bash
cd venturex/backend
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Frontend

```bash
cd venturex/frontend
npm install
```

### Dependency notes

- **`@types/node`** is a frontend dev dependency. `tsc --noEmit` needs it because
  `vite.config.ts` imports `node:url`. Without it a fresh install fails the typecheck step
  of `npm run build`.
- **`pypdf==3.17.4`** is in `backend/requirements.txt` for local PDF checks only. The app
  does not import it at run time. Use this version: older 3.0.x pins are not on PyPI, so
  `pip install` fails.
- All backend pins are exact. `pip install -r requirements.txt` and `npm install` install
  everything the build and the 225 tests need; no extra packages are required.

### Environment

Both files are optional. The defaults work with `dev.sh` and two-terminal runs.

```bash
# Backend: copy from the venturex/ folder to backend/.env
cp .env.example backend/.env

# Frontend: only if the browser must call the API directly (not through the proxy)
cp frontend/.env.example frontend/.env
```

Do not create `frontend/.env` for a local run. With no `VITE_API_BASE_URL`, the browser
calls `/api` on `127.0.0.1:5173` and Vite proxies that to the backend on port 8000, so there
is no CORS or host mismatch. Set `VITE_API_BASE_URL` to the backend origin (no `/api`
suffix) only when the frontend and the backend run on different hosts.

### Database initialisation (repeatable)

The database is created and seeded from scratch, skip if `backend/data/venturex.db` exists:

```bash
cd venturex/backend
source .venv/bin/activate
python -m app.database.init_db init   # creates schema + synthetic QuickBite data
```

To rebuild from zero: `python -m app.database.init_db reset` (deletes the database file
and seeds it again). Seeding is deterministic in shape (realistic distributions) and takes
a few seconds. `app/database/seed.py` holds the data generators; it is a module, not a
command, so run `init_db` as shown. The seed writes 13 tables; app startup then adds the
other four (`market_research`, `imported_competitor`, `recommendation`,
`recommendation_note`) through SQLAlchemy, for 17 in total.

---

## 12. How to Run the Application

### One command (recommended)

```bash
cd venturex
./dev.sh
```

`dev.sh` starts the API on `127.0.0.1:8000`, waits for `/api/health` to answer, then starts
Vite on `127.0.0.1:5173`. Ctrl-C stops both. `BACKEND_RELOAD=1 ./dev.sh` adds `--reload`.

### Two terminals

```bash
# Terminal 1 — backend
cd venturex/backend && source .venv/bin/activate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — frontend
cd venturex/frontend
npm run dev
```

Open <http://127.0.0.1:5173>. API docs: <http://127.0.0.1:8000/docs>.
Health check: `curl http://127.0.0.1:8000/api/health`.

---

## 13. API Documentation

87 endpoints under `/api`, documented interactively at `/docs` (Swagger UI) and `/redoc`.
Every success response uses the envelope
`{ "success": true, "data": ..., "filters": {...}, "meta": {...} }`; errors return
`{ "success": false, "error": { "code", "message" } }`.

| Group | Representative endpoints |
|---|---|
| Health | `GET /api/health` |
| Overview | `GET /api/overview/kpis`, `/revenue-trend`, `/city-performance`, `/category-performance` |
| Revenue | `GET /api/revenue/summary`, `/daily`, `/weekly`, `/monthly`, `/growth`, `/by-weekday`, `/by-hour`, `/by-city`, `/by-category`, `/insights`, `/export` |
| Customers | `GET /api/customers`, `/summary`, `/segments`, `/rfm`, `/cohorts`, `/clv`, `/churn-risk`, `/top`, `/retention`, `/{customer_id}` |
| Products | `GET /api/products`, `/summary`, `/performance`, `/top`, `/categories`, `/profitability`, `/classification`, `/trends`, `/low-performing` |
| Marketing | `GET /api/marketing/summary`, `/campaigns`, `/discount-analysis`, `/campaign-performance`, `/roi`, `/customer-segments` |
| Finance | `GET /api/finance/summary`, `/profitability`, `/monthly-expenses`, `/profitability-breakdown`, `/expenses-by-category`, `/city-profitability`, `/break-even`, `/insights`; `POST /api/finance/scenario` |
| Cities | `GET /api/cities`, `/performance`, `/comparison` |
| Expansion | `GET /api/expansion/cities`, `/score`, `/recommendations` |
| Market | `GET /api/market/overview`, `/cities`, `/city-opportunity`, `/competitors`, `/competitor-analysis`, `/imported-data`, `/expansion-report/{city_id}`; `POST /api/market/calculate-scores`, `/import` |
| Recommendations | `GET /api/recommendations`, `/summary`, `/insights`, `/priority-analysis`, `/impact-analysis`, `/{id}`; `POST /generate`, `/{id}/notes`; `PATCH /{id}/status`, `/{id}/assign` |
| Reports | `GET /api/reports/templates`, `/download/{report_id}`, `/history`; `POST /api/reports/preview`, `/generate`, `/export-data`; `DELETE /api/reports/{report_id}` |
| Data | `POST /api/data/upload`; `GET /api/data/clean`, `/status` |

**Shared query filters** (accepted where applicable): `start_date`, `end_date` (YYYY-MM-DD),
`city_id`, `category`, `order_status`, `segment`, `page`, `page_size`.

Example:

```bash
curl "http://127.0.0.1:8000/api/revenue/summary?start_date=2025-01-01&end_date=2025-12-31&city_id=1"

curl -X POST http://127.0.0.1:8000/api/reports/generate \
  -H 'Content-Type: application/json' \
  -d '{"report_type":"executive","format":"pdf"}'
```

---

## 14. Testing Instructions

### Backend (pytest)

```bash
cd venturex/backend
source .venv/bin/activate
python -m pytest tests/ -v
```

15 test modules plus shared fixtures (`tests/conftest.py`) covering services, accounting
rules, filters, API contracts, recommendations and report generation. Last verified run:
**225 tests passed** in ~10 s on a freshly seeded database (a re-run on a warm one
takes ~7 s).

### Frontend (TypeScript + build)

```bash
cd venturex/frontend
npx tsc --noEmit      # or: npm run typecheck
npm run build         # typecheck + production bundle
```

### Report smoke test

```bash
cd venturex/backend
python - <<'PY'
from fastapi.testclient import TestClient
from app.main import app
c = TestClient(app)
for t in ["executive","revenue","customer","product","marketing","financial","market_expansion","recommendations"]:
    for f in ["pdf","xlsx","csv","json"]:
        r = c.post("/api/reports/generate", json={"report_type": t, "format": f})
        print(t, f, r.status_code)
PY
```

---

## 15. Deployment Instructions

The project is **deployment-ready but not deployed**. Nothing below is claimed as done.

### Frontend → Vercel or Netlify
1. Root directory: `venturex/frontend`; build command `npm run build`; output `dist`.
2. Environment variable: `VITE_API_BASE_URL=https://<your-backend-host>` (no `/api` suffix).
3. SPA routing: add a rewrite of all paths to `/index.html` (Vercel does this for Vite
   automatically; on Netlify add `/* /index.html 200`).
4. Free-tier limits: Vercel/Netlify hobby plans cap build minutes and bandwidth; both are
   adequate for a demo.

### Backend → Render (or Railway / Fly.io)
1. Root directory: `venturex/backend`.
2. Build: `pip install -r requirements.txt`.
3. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
4. Environment:
   - `VENTUREX_DATABASE_URL` — SQLite on a Render disk works for a demo; the free tier has an
     **ephemeral filesystem**, so data resets on redeploy unless a persistent disk is attached
     (paid). Use PostgreSQL for anything durable.
   - `VENTUREX_REPORTS_DIR` — folder for generated report files (default `backend/reports`).
     Point it at a persistent disk if you want downloads to survive a redeploy.
   - `VENTUREX_CORS_ORIGINS=https://<your-frontend>.vercel.app`
5. Free-tier limits: services sleep after inactivity (cold start of tens of seconds) and
   monthly instance hours are capped.

### Database
- **SQLite (local demo, current default):** zero configuration; file at
  `backend/data/venturex.db`; single-writer, not suitable for concurrent production writes.
- **PostgreSQL migration (documented, not executed):**
  1. `pip install psycopg2-binary`
  2. Set `VENTUREX_DATABASE_URL=postgresql+psycopg2://user:pass@host:5432/venturex`
  3. Create tables with the SQLAlchemy `metadata.create_all` path from
     `app/database/sa_models.py`; `python -m app.database.init_db init` only seeds the
     local SQLite file.
  4. Review SQLite-specific SQL (date functions in `app/analytics/*`) before switching —
     some date truncation would need `date_trunc` equivalents.
- Credentials are read from environment variables only; nothing is hardcoded.

---

## 16. Limitations

- **Synthetic data only.** QuickBite is fictional; no conclusion transfers to a real market.
- **Historical CLV, not predictive.** CLV is computed from realised revenue; there is no
  probabilistic lifetime model.
- **Churn risk is a rule-based proxy** (recency/frequency thresholds), not a trained classifier.
- **Marketing attribution is first-touch by campaign link**, not a media-mix or multi-touch model.
- **Market-opportunity scores** are a transparent weighted model over provided inputs; they are
  not verified market research and depend entirely on the imported figures.
- **Operating expenses** exist only for months covered by expense records; outside that window
  net profit is shown as unavailable rather than assumed zero.
- **SQLite** limits concurrent writes; PostgreSQL migration is documented but not performed.
- **Report history is in memory** — it resets when the backend restarts (files remain on disk).
- **Returns** are excluded from revenue via `is_returned`; there is no partial-refund ledger.
- No authentication or multi-user access control; the platform assumes a trusted single user.

---

## 17. Future Enhancements

- PostgreSQL + Alembic migrations and a scheduler for nightly metric snapshots.
- Persist report history and recommendation state in the database instead of memory.
- Train a real churn classifier and compare it against the rule-based proxy.
- Multi-touch attribution and marketing-mix modelling for campaigns.
- Role-based access, saved filter views and scheduled email report delivery.
- Export to Google Sheets / BI tools and a read-only public demo mode.
- Dockerise the stack and add CI (pytest + `tsc --noEmit` + build) on every push.

---

## Repository Layout

```
venturex/
├── backend/
│   ├── app/
│   │   ├── analytics/     # queries, financials, metrics, RFM, cohorts
│   │   ├── api/           # dependencies (get_db)
│   │   ├── core/          # settings (VENTUREX_* env)
│   │   ├── database/      # sa_models.py, session.py, seed.py
│   │   ├── routes/        # 12 mounted routers + health in main.py
│   │   ├── schemas/       # Pydantic models
│   │   ├── services/      # business logic per module
│   │   └── main.py        # FastAPI app
│   ├── tests/             # 225 pytest tests, 15 modules
│   ├── data/              # SQLite database (generated)
│   ├── reports/           # generated report files
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/  pages/  layouts/  charts/
│   │   ├── hooks/  services/  types/  lib/
│   │   └── styles/
│   ├── .env.example
│   └── package.json
├── docs/                  # ARCHITECTURE.md (Mermaid), PORTFOLIO.md, module notes
├── screenshots/
├── dev.sh
├── .env.example
├── .gitignore
└── README.md
```

## Data & Ethics

Every dataset is generated locally by `backend/app/database/seed.py`. No personal data,
proprietary data or scraped data is included. All API responses, report footers and exports
carry a `SYNTHETIC DEMO DATA` label.

## License

MIT.
