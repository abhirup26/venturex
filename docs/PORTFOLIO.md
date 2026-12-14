# VentureX — Portfolio & Placement Preparation

Materials for Data Analyst, Business Analyst and Strategy Analyst interviews, built from the
real VentureX codebase. Nothing here invents metrics, users, revenue or performance
improvements — QuickBite is fictional and the data is synthetic.

Contents
- [A. Project summary](#a-project-summary)
- [B. Resume project description](#b-resume-project-description)
- [C. Two-minute interview explanation](#c-two-minute-interview-explanation)
- [D. 25 technical interview questions](#d-25-technical-interview-questions)
- [E. 10 business case questions](#e-10-business-case-questions)
- [F. Five-minute demonstration script](#f-five-minute-demonstration-script)

---

## A. Project summary

**VentureX** is a business-intelligence and strategy platform built around **QuickBite**, a
fictional multi-city Indian food-delivery company. It ingests the company's transactional
records — orders, line items, customers, products, cities, campaigns, discounts, expenses and
competitor estimates — and turns them into the four things a growth team actually needs:

1. **One version of the truth.** A single metric layer defines revenue, COGS, gross profit,
   contribution profit, AOV and retention once, and every dashboard card, API response and
   exported report reads from it.
2. **Diagnosis.** RFM customer segmentation, product profitability, discount/marketing
   performance, city profitability, expense coverage and market-opportunity scoring.
3. **Prioritised action.** A rule-based recommendation engine that fires only when a metric
   crosses a threshold, and attaches the evidence, the business impact, the recommended action
   and a priority to each recommendation.
4. **Deliverables.** Eight report templates (executive, revenue, customer, product, marketing,
   financial, market expansion, recommendations) exported to PDF, Excel, CSV and JSON.

**Business impact, honestly stated:** VentureX does not claim any real-world uplift. Its value
is the *decision loop it makes possible* — consistent definitions, faster diagnosis, quantified
evidence per recommendation, and a board-ready report generated from the same numbers the
analyst just reviewed. In an interview, describe it as "the analytical layer a growth team
would need before it can act", not as a product that improved a metric.

**Stack:** React 18 with TypeScript 5.7, Vite 6, Tailwind 3.4 and Recharts 2.15; FastAPI 0.115 +
SQLAlchemy 2.0 + Pydantic v2; SQLite; pandas 2.1 and NumPy 1.26; ReportLab 4.2 and openpyxl 3.1
for exports; pytest 8.3 for 225 API and business-rule tests.

---

## B. Resume project description

Use three to five of these, chosen to match the role you are applying for.

- **Built an end-to-end business-intelligence platform (React + FastAPI + SQLite)** modelling a
  multi-city food-delivery business across 17 related tables, exposing 87 REST endpoints and a
  10-page dashboard with shared date/city filters, KPI cards and Recharts visualisations.
- **Designed a single metric/accounting layer** (SQLAlchemy + reusable query modules) that
  enforces completed-only, non-returned order scope, separates discounts from net revenue,
  treats missing cost data as unknown rather than zero, and guarantees dashboard, API and
  exported reports report identical figures.
- **Implemented RFM customer segmentation** (recency/frequency/monetary quantile scoring into
  Champions, Loyal, Potential Loyalist, New, At Risk and Lost), plus repeat-purchase,
  retention, cohort and historical-CLV analysis with a transparent rule-based churn proxy.
- **Engineered a 30+ rule business-recommendation engine** that derives each recommendation —
  evidence, quantified impact, action and High/Medium/Low priority — from live query results,
  with persisted triage state (status, owner, notes).
- **Delivered an eight-template reporting engine** producing PDF (ReportLab), multi-sheet Excel
  (openpyxl), CSV and JSON exports of the same computed metrics, with preview, download,
  history, deletion and a path-traversal-safe download contract.
- **Established test coverage of 225 pytest cases** across analytics, accounting rules,
  filters, API contracts and report generation, and a TypeScript-clean React build
  (`tsc --noEmit` + Vite production bundle).

Do **not** add lines like "improved retention by 18%" — no such measurement exists here.

---

## C. Two-minute interview explanation

> "VentureX is a business-intelligence platform I built for a fictional Indian food-delivery
> company called QuickBite. I wanted to demonstrate the full analyst loop, not just charts.
>
> The starting point is the data model. There are seventeen tables — orders, order items,
> customers, products, cities, campaigns, discounts, discount usage, campaign usage, payments,
> deliveries, expenses, competitors, imported market research, imported competitors, and the
> recommendation tables — with the grain of each table deliberately explicit. That matters because the
> most common analytics bug in a project like this is double counting: joining orders to order
> items and then summing order value inflates revenue. So I centralised the accounting rules in
> one module: revenue only counts completed, non-returned orders, order value is already net of
> discount, COGS comes from line-level cost, and a missing cost is treated as unknown rather
> than zero.
>
> On top of that sits a services layer: revenue, customers, products, marketing, finance,
> cities, market expansion. Every one of them takes the same validated filter object — date
> range, city, category, segment — so the definitions cannot drift. The React dashboard, the
> REST API and the report exporter all call those same service functions. That is the design
> decision I am proudest of: a number on screen and the number in an exported PDF cannot
> disagree.
>
> The analytical layer includes RFM segmentation, product profitability, discount analysis,
> expense-coverage-aware P&L, and a transparent weighted market-opportunity score. Then a
> rule-based recommendation engine turns those metrics into prioritised actions — each one with
> its evidence, impact and suggested action, so a recommendation is auditable rather than an
> opinion.
>
> Finally, eight report templates in PDF, Excel, CSV and JSON, all generated from the same
> metric layer, with preview, download and history.
>
> The honest limitations: the data is synthetic, CLV is historical not predictive, churn risk
> is a rule-based proxy, and the market scores are a model output rather than market research.
> I would rather state those clearly than overclaim."

Trim to two minutes by dropping the limitations sentence into one clause if pressed for time.

---

## D. 25 technical interview questions

### Python

**1. Why did you separate services from route handlers?**
Routes should parse and validate input, then delegate. All business logic lives in
`app/services/*`, which means the REST API, the recommendation engine and the report builders
share one implementation. Testing a metric does not require going through HTTP.

**2. Where do you use pandas versus plain SQL?**
SQLAlchemy Core does the aggregation in the database — filtering, grouping, summing — so the
large tables stay in SQLite and one query result lands in Python. pandas is used for reshaping
and scoring where it is clearer: RFM quantiles, growth comparisons and DataFrame-to-dict
shaping for reports and exports.

**3. How do you avoid floating-point errors in money calculations?**
Values are stored and summed as floats in SQLite (documented limitation). For a production
finance system I would store integer paise or `Numeric(12,2)` and round only at presentation,
and I would never round intermediate aggregates.

**4. How is the config handled?**
`pydantic-settings` with a `VENTUREX_` env prefix and `.env` support. No secrets in source;
CORS origins, database URL and pagination limits are all environment-driven.

### SQL

**5. Show how you would compute monthly revenue for completed orders.**

```sql
SELECT substr(order_date, 1, 7) AS month,
       SUM(order_value)        AS revenue,
       COUNT(*)                AS orders
FROM orders
WHERE status = 'completed'
  AND is_return = 0
GROUP BY month
ORDER BY month;
```

**6. How do you prevent double counting when joining orders to order items?**
Aggregate item-level metrics to order grain in a subquery first, then join — or never mix the
two grains in one aggregate. `order_value` is summed from `orders` alone; COGS is summed from
`order_item` alone; both are combined only after each is at the same grain.

**7. What is a window function you would use here?**
Ranking products inside each category by revenue, or computing month-over-month growth with
`LAG(revenue) OVER (ORDER BY month)`. The app computes growth in Python for portability across
SQLite/PostgreSQL, but `LAG` is the cleaner SQL version.

**8. What indexes did you add and why those?**
The seeded schema has no extra indexes yet; it ships with the primary keys and with a unique
index on each business key (`orders.order_id`, `customer.customer_id`, and so on), because
those keys drive the joins and the import checks. The next step I would take is a composite
index on `orders (status, is_return, order_date)` plus one on `orders (city_id, order_date)`,
which cover the scope filter and the time-window queries. I have not measured that change, so
I describe it as a plan rather than a result.

**9. How would you find customers who have not ordered in 90 days?**

```sql
SELECT c.customer_id, MAX(o.order_date) AS last_order
FROM customer c
LEFT JOIN orders o
       ON o.customer_id = c.customer_id
      AND o.status = 'completed'
GROUP BY c.customer_id
HAVING last_order IS NULL OR last_order < date('now', '-90 day');
```

### Pandas

**10. How do you score RFM with pandas?**
Build one row per customer with recency (days since last order), frequency (order count) and
monetary (revenue sum), then `pd.qcut` each into score buckets and combine them into segment
labels. Quantiles keep the segments relative to the current customer base, which is the point
of RFM.

**11. What breaks RFM if you are not careful?**
Ties in `qcut` (duplicate bin edges) raising, customers with a single order landing in a
high-frequency bucket, and silently scoring customers who only have cancelled orders. The
implementation scopes to completed, non-returned orders and handles duplicate edges.

**12. How do you compare two periods of unequal length?**
You do not. The comparison window is forced to the same length as the selected window; when no
prior period exists, growth falls back to first-half vs second-half of the current window and
the API says which basis it used.

### FastAPI

**13. How are errors returned?**
A consistent envelope: success responses are `{success, data, filters, meta}`, failures are
`{success, error: {code, message}}`. Handlers in `main.py` convert unexpected exceptions, and
routes re-raise `HTTPException` so a validation failure stays a 400/404 instead of becoming a
500 — a bug I actually found and fixed with a test.

**14. How is the DB session managed?**
A `get_db` dependency yields one SQLAlchemy session per request and closes it afterwards, so a
failed request cannot leak state into the next one.

**15. How do you validate query parameters?**
Pydantic-shaped function signatures plus a shared `Filters` object that parses ISO dates,
rejects inverted ranges, and canonicalises city/category/segment/status against the data — so
`completed` and `Completed` cannot produce different results.

### React

**16. How is data fetching organised?**
One Axios client with an interceptor that retries idempotent GETs on gateway failures and maps
transport errors to a readable message; one hook per domain (`useRevenueData`,
`useCustomerIntel`, …) that owns loading, error and empty state; pages stay declarative.

**17. How do filters propagate?**
A single global filter context (date range, city). Hooks include the filters in their request
key, so changing a filter refetches every dependent panel with consistent parameters — no page
can display two different date ranges at once.

**18. How do you keep API types honest?**
`src/types/*` mirrors the API payloads, and the build runs `tsc --noEmit`, so a backend shape
change surfaces as a type error rather than a runtime `undefined` in a chart.

### Data visualisation

**19. How do you choose chart types here?**
Trend over time → line/area; comparison across categories → horizontal bar (city, product);
composition → stacked bar or share table; distribution → the segment table with counts and
revenue share. Pie charts are avoided for more than three slices.

**20. What makes a dashboard trustworthy?**
Consistent definitions, consistent units (one INR formatter), explicit unavailable states
instead of zeros, and captions stating the basis (period, filters, comparison window).

### Business intelligence & financial metrics

**21. Define revenue, gross profit and contribution profit as implemented.**
Revenue = sum of `order_value` for completed, non-returned orders (net of discount). Gross
profit = revenue − COGS (line-level cost). Contribution profit = gross profit − delivery cost —
the profit that survives the variable costs of serving the order.

**22. How do you handle a period with no expense data?**
Net profit is returned as `null` with a warning and the UI shows "unavailable", because
assuming zero expenses would overstate profit. Expense coverage is checked before any net-profit
number is produced.

### Recommendation logic

**23. How does the recommendation engine avoid being a random list?**
Each rule is a pure function over computed metrics with an explicit threshold; it fires only
when the threshold is crossed in the current filter window, and it returns the triggering
value as evidence. Priority comes from estimated impact × confidence × urgency, so the list is
ranked by the same reasoning a human would apply.

### Database design

**24. Why a surrogate `id` plus a business key like `customer_id`?**
Foreign keys join on the integer PK (fast, compact); business keys (order codes, city codes,
campaign codes) stay unique and stable for imports, exports and human-readable reports.

### Project architecture

**25. What would you change if this had to serve 50 concurrent analysts?**
Move to PostgreSQL, add caching for the expensive read-only aggregates (Redis or materialised
views refreshed on a schedule), paginate every list endpoint, move report generation to a
background worker with object storage for the files, and persist report history in the
database. None of that is required for a demo, and I would not add it without the load.

---

## E. 10 business case questions

**1. QuickBite's revenue is growing but net profit is flat. Where do you look first?**
Decompose the P&L bridge: discounts, COGS ratio, delivery cost, and expense coverage. Growth
funded by deeper discounts shows up as rising discount spend with a falling contribution
margin; growth with rising COGS share points to product mix or supplier cost. The finance module
exposes each line separately so the cause is attributable, not guessed.

**2. Discount usage is rising. Is that good or bad?**
Only the incremental margin answers that. Compare AOV and order volume with vs without
discounts, then check whether discounted orders still carry positive contribution after COGS and
delivery. If volume rises while contribution per order falls below the break-even threshold,
the discount is buying revenue, not profit.

**3. How would you reduce churn among high-value customers?**
Use RFM to isolate Champions and At Risk customers with high monetary scores, then measure
their recency distribution. The action differs by segment: At Risk high-value customers justify
a personal win-back, while Lost low-value customers usually do not justify the contact cost.

**4. A city has high order volume but poor profitability. What is the diagnosis?**
Compare delivery cost per order, AOV, discount depth and product mix for that city against the
portfolio. High volume with thin margin typically comes from long delivery distances, heavy
discounting, or a low-margin category mix — each has a different fix (radius, promo policy,
menu mix).

**5. Leadership wants to expand to three new cities. How do you choose?**
Score candidate cities on demand, order growth, AOV, competition intensity, delivery cost and
expected profitability using explicit weights, then present ranked options with the assumptions
that drive the ranking. Weights are a business judgement, so make them visible and adjustable
rather than hiding them in a black box.

**6. What would you do if the market data for a new city is unreliable?**
State the confidence explicitly: show the score with a sensitivity check across weight sets,
and mark the inputs as imported estimates. If the ranking flips under reasonable weight changes,
the honest recommendation is "pilot, do not commit capital".

**7. Marketing wants a larger budget. What evidence do you ask for?**
Attributed revenue per campaign, ROI where attribution exists, and the marginal effect of the
last rupee spent. In this dataset attribution is first-touch campaign linkage, so I would say
plainly that it is correlation-adjacent, and propose a holdout or geo test before scaling spend.

**8. Which products should be removed from the menu?**
Low units sold, low margin, and no strategic role (basket-builder or category anchor). The
classification view separates "low volume" from "low margin" because a high-volume, low-margin
item may still drive traffic, while a low-volume, high-margin item may be worth keeping as a
premium option.

**9. How do you set a target for next quarter without inventing numbers?**
Use the observed growth rate over the selected window as the base case, then present a range
from the historical variance rather than a single point. Label it a projection, and state that
it assumes the same discount intensity and city mix.

**10. An executive says "our retention is fine at 60%". How do you respond?**
Ask what the denominator is. Retention here is customers active in both periods over customers
active in the earlier period, filtered by the selected window. A 60% figure with a shrinking
active base means you are retaining a larger share of a smaller population — which is why
retention is always shown alongside active-customer counts and repeat-purchase rate.

---

## F. Five-minute demonstration script

Total: ~5 minutes. One browser tab, one terminal ready. Speak in outcomes, not endpoints.

**0:00 — Overview (45 s).**
Open `http://127.0.0.1:5173`. "This is the executive view: revenue, orders, AOV, gross profit,
contribution margin, active customers, retention and growth — all from the same metric layer."
Point at the trend chart and the city/category split. Set the global date filter and city filter
to show every panel re-fetch together. Mention the business-insights panel: rules over the
computed values, not static text.

**0:45 — Revenue Analytics (30 s).**
Open Revenue. Weekly/monthly series, growth vs the equal-length previous window, weekday and
hour peaks. "Peak periods are where staffing and promo timing decisions are made."

**1:15 — Customer Intelligence (45 s).**
Open Customers. "RFM on recency, frequency, monetary. Champions and Loyal carry most revenue;
At Risk is where intervention still pays." Show the segment table with counts and revenue
share, then retention and the rule-based churn proxy. Say clearly: CLV here is historical, not
predictive.

**2:00 — Product & Marketing (40 s).**
Products: best sellers, category margin, low performers with the classification split. Marketing:
discount spend, discounted-order share, AOV with vs without discounts, campaign ROI where
attribution exists. "This is where you catch revenue that is being bought with margin."

**2:40 — Financial Analysis (40 s).**
Finance: gross sales → discounts → refunds → net revenue → COGS → gross profit → expenses → net
profit. Highlight the expense-coverage rule: outside covered months, net profit shows as
unavailable rather than zero. Show city profitability.

**3:20 — Market Expansion (40 s).**
Expansion: city comparison on demand, growth, AOV, competition, delivery cost, profitability;
the weighted opportunity score with adjustable weights; ranked recommendations with reasons and
risks. "The weights are a business judgement, and they are visible — that is the point."

**4:00 — Business Recommendations (30 s).**
Recommendations: prioritised list, each with evidence, impact and action. Filter by High
priority. Show that a recommendation can be triaged — status, owner, note — and that it
disappears or changes when the underlying metric moves.

**4:30 — Reports & Export (30 s).**
Reports: pick Executive, preview it (KPIs, sections, methodology), generate PDF, download and
open it. Then generate the same report as Excel to show the multi-sheet workbook with the
methodology sheet. Close on: "Same numbers as the dashboard, one click from a board pack."

**Closing line.** "The point of the project is the definition layer: one accounting model behind
dashboards, API, recommendations and exports — so the analysis and the report cannot disagree."

### Demo readiness checklist
- [ ] `cd venturex && ./dev.sh` — API answers `/api/health`, Vite serves 5173
- [ ] Reports page: at least one PDF and one XLSX already generated
- [ ] Filter reset to a date range with data (defaults are fine)
- [ ] Have the limitation answers ready: synthetic data, historical CLV, rule-based churn,
      weighted market score
