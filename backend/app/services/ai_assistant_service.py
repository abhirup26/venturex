"""Grounded business AI assistant.

This module is deterministic. It answers a question by reading facts from the
Facts and Evidence Layer (app.facts) and writing a sentence that uses only those
values. There is no language model and no generated number.

Response shape
--------------
{
  "question": str,
  "status": "answered" | "insufficient_data" | "unclear_question",
  "answer": str,
  "metrics": {...},            # flat view of the facts used, for the UI
  "facts": [...],              # full Fact records with scope/source/method/assumptions/gaps
  "evidence": [...],           # short human-readable lines
  "assumptions": [...],
  "gaps": [...],
  "uncertainty": {...},
  "limitations": [...],
  "period": {...},
  "note": str
}

Rules
-----
1. A question that names no analysable topic returns "unclear_question" with
   suggestions. It never invents an answer.
2. A question that needs data the database does not have returns
   "insufficient_data" with the reason and what would be needed. It never
   returns a generic recommendation.
3. "Churn risk" is only answered from the trained churn model when that model
   is ready. Otherwise it returns insufficient data, because the 90-day
   heuristic in the old implementation is a proxy, not a forecast.
4. Anomalies are reported with the method (2/3 sigma on daily revenue) and are
   labelled as statistical outliers, not causes.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence, Tuple

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.sa_models import City, Customer, Order, OrderItem, Product
from app.facts import (
    InsufficientData,
    Fact,
    core_facts,
    evidence_lines,
    facts_all,
    facts_report,
    get_fact,
    insufficient,
)
from app.ml.classification import predict_churn
from app.ml.model_store import load_metadata
from app.services.filters import Filters
from app.services.scope import data_range

DEFAULT_LIMIT = 5
UNSUPPORTED_HINT = (
    "VentureX can answer questions about revenue, orders, customers, products, "
    "cities, payments, expenses and marketing campaigns from the current dataset. "
    "It does not answer questions about future outcomes unless a forecast model is ready."
)


# ---------------------------------------------------------------------------
# Intent detection
# ---------------------------------------------------------------------------

_TOPIC_PATTERNS: List[Tuple[str, str]] = [
    ("product", r"\b(product|sku|category|item|items)\b"),
    ("city", r"\b(city|location|state|cities)\b"),
    ("customer", r"\b(customer|customers|churn|churn risk|at risk|retention|leave)\b"),
    ("payment", r"\b(payment|payments|paid|refund|refunds)\b"),
    ("expense", r"\b(expense|expenses|cost|costs|overhead|margin)\b"),
    ("marketing", r"\b(marketing|campaign|campaigns|ad spend|ads)\b"),
    ("revenue", r"\b(revenue|sales|sale|income|turnover)\b"),
    ("orders", r"\b(order|orders|order volume|transactions)\b"),
    ("coverage", r"\b(coverage|data quality|missing data|how complete|completeness)\b"),
]

_TOPIC_ORDER = ["revenue", "orders", "customer", "product", "city", "payment", "expense", "marketing", "coverage"]

# Questions that need a forecast and should not be answered by a heuristic.
FORECAST_HINTS = re.compile(
    r"\b(forecast|predict|prediction|future|next (month|week|day)|will (sales|revenue|demand)|project(ed|ion))\b",
    re.IGNORECASE,
)
CHURN_HINTS = re.compile(r"\b(churn|churn risk|at[- ]risk|customer (retention|lifetime|ltv)|will (they|customers) leave)\b", re.IGNORECASE)
ANOMALY_HINTS = re.compile(r"\b(anomal|outlier|spike|drop|unexpected|abnormal|unusual)\b", re.IGNORECASE)
COMPARISON_HINTS = re.compile(
    r"\b(compare|compared|versus|vs|growth|change|increase|decrease|trend|month[- ]over[- ]month|period)\b",
    re.IGNORECASE,
)


def _normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question or "").strip()


def _detect_topic(question: str) -> Optional[str]:
    q = question.lower()
    # Specific terms win over broad ones.
    if "product" in q or "sku" in q:
        return "product"
    if "city" in q:
        return "city"
    if "campaign" in q or "marketing" in q or "ad spend" in q:
        return "marketing"
    if "expense" in q or "overhead" in q:
        return "expense"
    if "payment" in q or "refund" in q:
        return "payment"
    if "churn" in q or "at risk" in q or "retention" in q:
        return "customer"
    if "customer" in q:
        return "customer"
    for topic, pattern in _TOPIC_PATTERNS:
        if re.search(pattern, q):
            return topic
    return None


def _needs_compared_period(question: str) -> bool:
    return bool(COMPARISON_HINTS.search(question or ""))


# ---------------------------------------------------------------------------
# Answering helpers
# ---------------------------------------------------------------------------


def _filters_from_period(period: Optional[Dict[str, str]]) -> Filters:
    filters = Filters()
    if not period:
        return filters
    start = period.get("start")
    end = period.get("end")
    if start and end:
        try:
            filters = filters.with_dates(date.fromisoformat(str(start)[:10]), date.fromisoformat(str(end)[:10]))
        except ValueError:
            return Filters()
    return filters


def _fact_value(metrics: Dict[str, Any], fact: Fact) -> None:
    """Copy a scalar or list length into the flat metrics view."""
    key = fact.key.replace(".", "_")
    value = fact.value
    if isinstance(value, (list, dict)):
        metrics[key + "_count"] = len(value)
        metrics[key] = value[0] if isinstance(value, list) and value else None
    else:
        metrics[key] = value


def _format_money(value: float) -> str:
    return f"INR {value:,.2f}"


def _format_ratio(value: float) -> str:
    return f"{value * 100:.1f}%"


def _answer_why(
    question: str,
    facts: Sequence[Fact],
    *,
    period: Dict[str, str],
    limitations: Sequence[str],
) -> Dict[str, Any]:
    """Answer a "why" question with the largest observed drivers.

    This reports concentration and composition from the data. It does not claim
    causation: a big city or product is not proof that it caused a change.
    """
    metrics: Dict[str, Any] = {}
    by_key = {f.key: f for f in facts}
    cities = by_key.get("revenue.by_city")
    products = by_key.get("revenue.by_product")

    if cities is None and products is None:
        return insufficient(
            "No revenue-by-group facts are available to explain the question.",
            period=period,
        ) | {"question": question, "limitations": list(limitations), "note": UNSUPPORTED_HINT}

    for fact in facts:
        _fact_value(metrics, fact)

    lines: List[str] = []
    gaps: List[str] = []
    assumptions: List[str] = []
    evidence = evidence_lines(list(facts), max_items=4)

    if cities is not None and isinstance(cities.value, list) and cities.value:
        total = sum(float(row["revenue"]) for row in cities.value)
        top = cities.value[0]
        share = float(top["revenue"]) / total if total else 0
        lines.append(
            f"The largest city by revenue is {top['city']} at {_format_money(float(top['revenue']))} "
            f"({_format_ratio(share)} of the {len(cities.value)} cities with data)."
        )
        rest = total - float(top["revenue"])
        lines.append(f"All other cities combined account for {_format_money(rest)}.")
        gaps.append("A city's size is not evidence that it caused a revenue change.")

    if products is not None and isinstance(products.value, list) and products.value:
        total = sum(float(row["revenue"]) for row in products.value)
        top = products.value[0]
        share = float(top["revenue"]) / total if total else 0
        lines.append(
            f"The top product by revenue is {top['product']} at {_format_money(float(top['revenue']))} "
            f"({_format_ratio(share)} of the {len(products.value)} products with data)."
        )
        negative = [row for row in products.value if float(row["gross_margin"]) < 0]
        if negative:
            lines.append(
                f"{len(negative)} product(s) have negative gross margin, such as "
                f"{negative[0]['product']} ({_format_money(float(negative[0]['gross_margin']))})."
            )
            gaps.append("Negative-margin products may reflect cost or pricing data that needs review.")
        assumptions.append("Product mix is reported for completed, non-returned orders only.")

    if not lines:
        return insufficient(
            "The data does not support a driver explanation for this question.",
            period=period,
        ) | {"question": question, "limitations": list(limitations), "note": UNSUPPORTED_HINT}

    lines.append(
        "These are observed drivers in the data, not proven causes. A real explanation "
        "needs a controlled comparison over time and a check of external factors."
    )

    return {
        "question": question,
        "status": "answered",
        "answer": " ".join(lines),
        "metrics": metrics,
        "facts": [f.to_dict() for f in facts],
        "evidence": evidence,
        "assumptions": list(dict.fromkeys(assumptions)),
        "gaps": list(dict.fromkeys(gaps)),
        "uncertainty": {"ranges": [], "note": "No range was estimated; this is a descriptive breakdown."},
        "limitations": list(limitations),
        "period": period,
        "note": (
            "Deterministic answer from database facts. It describes what is large in the data; "
            "it does not claim why the business changed."
        ),
    }


def _answer_with_facts(
    question: str,
    facts: Sequence[Fact],
    *,
    period: Dict[str, str],
    limitations: Sequence[str],
) -> Dict[str, Any]:
    """Build a response from a set of facts. Used when the topic is known."""
    metrics: Dict[str, Any] = {}
    for fact in facts:
        _fact_value(metrics, fact)

    by_key = {f.key: f for f in facts}
    revenue = by_key.get("revenue.total")
    orders = by_key.get("orders.count")
    coverage = by_key.get("data.coverage")
    cities = by_key.get("revenue.by_city")
    products = by_key.get("revenue.by_product")
    payments = by_key.get("payments.coverage")
    expenses = by_key.get("expenses.coverage")
    marketing = by_key.get("marketing.performance")

    parts: List[str] = []
    gaps: List[str] = []
    assumptions: List[str] = []
    uncertainty: Dict[str, Any] = {"ranges": []}

    if revenue is not None:
        parts.append(f"Total revenue is {_format_money(float(revenue.value))} from "
                     f"{int(orders.value) if orders else 'the selected number of'} completed, non-returned orders.")
    if orders is not None and revenue is None:
        parts.append(f"There are {int(orders.value):,} completed, non-returned orders in the period.")

    if cities is not None and isinstance(cities.value, list) and cities.value:
        top = cities.value[0]
        parts.append(
            f"The highest-revenue city is {top['city']} at {_format_money(float(top['revenue']))} "
            f"across {int(top['orders']):,} orders."
        )
        if len(cities.value) > 1:
            second = cities.value[1]
            parts.append(
                f"The next is {second['city']} at {_format_money(float(second['revenue']))}."
            )

    if products is not None and isinstance(products.value, list) and products.value:
        top = products.value[0]
        parts.append(
            f"The top product by revenue is {top['product']} at {_format_money(float(top['revenue']))} "
            f"with a gross margin of {_format_money(float(top['gross_margin']))}."
        )

    if payments is not None:
        parts.append(
            f"{_format_ratio(float(payments.value))} of completed orders have a payment record."
        )
        gaps.append("A payment record is not proof that funds settled.")

    if expenses is not None:
        parts.append(f"Recorded expenses total {_format_money(float(expenses.value))}.")

    if marketing is not None and isinstance(marketing.value, list) and marketing.value:
        best = max(marketing.value, key=lambda row: float(row["revenue_attributed"] or 0))
        parts.append(
            f"The campaign with the most attributed revenue is {best['campaign']} "
            f"at {_format_money(float(best['revenue_attributed']))}."
        )
        gaps.append("Attribution is as recorded by the campaign system and was not re-derived.")

    if coverage is not None:
        parts.append(f"Order data covers {_format_ratio(float(coverage.value))} of the days in the period.")

    if not parts:
        return insufficient(
            "The available data does not contain a value for this question.",
            period=period,
        )

    # Evidence and limitations come from the facts themselves.
    evidence = evidence_lines(list(facts), max_items=6)
    for fact in facts:
        gaps.extend(fact.gaps)
        assumptions.extend(fact.assumptions)
        if fact.uncertainty.get("lower") is not None and fact.uncertainty.get("upper") is not None:
            uncertainty["ranges"].append(
                {"fact": fact.key, "lower": fact.uncertainty["lower"], "upper": fact.uncertainty["upper"],
                 "method": fact.uncertainty.get("method", "unspecified")}
            )

    answer = " ".join(parts)
    if _needs_compared_period(question) and not any(
        "previous" in (fact.methodology or "").lower() for fact in facts
    ):
        answer += (
            " This answer is a level, not a change. To show growth or decline, "
            "compare two equal-length periods."
        )

    return {
        "question": question,
        "status": "answered",
        "answer": answer,
        "metrics": metrics,
        "facts": [f.to_dict() for f in facts],
        "evidence": evidence,
        "assumptions": list(dict.fromkeys(assumptions)),
        "gaps": list(dict.fromkeys(gaps)),
        "uncertainty": uncertainty,
        "limitations": list(limitations),
        "period": period,
        "note": (
            "This answer is generated deterministically from database facts. "
            "It contains no language-model output and no forecast unless a model was ready."
        ),
    }


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


_DATE_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def _parse_explicit_dates(text: str) -> Optional[Tuple[date, date]]:
    """Return an explicit (start, end) window named in the question, if any.

    Supports "YYYY-MM-DD to YYYY-MM-DD", "YYYY-MM-DD through YYYY-MM-DD",
    "between YYYY-MM-DD and YYYY-MM-DD", and a single date meaning a whole
    day. Returns None when the question names no date range, so callers can
    fall back to the default period.
    """
    dates = [date(int(y), int(m), int(d)) for y, m, d in _DATE_RE.findall(text)]
    if not dates:
        return None
    # A range needs two or more dates; the earliest is the start, latest end.
    start, end = min(dates), max(dates)
    if start > end:
        start, end = end, start
    return start, end


def _filters_with_question_dates(question: str, base: Filters) -> Filters:
    """Apply a date window named in the question, when one is present.

    An explicit period must not be silently replaced by the default range:
    answering a 2020 question with 2025 data would be wrong. When the window
    is outside the data, the facts layer raises InsufficientData, which the
    caller turns into an insufficient_data answer.
    """
    parsed = _parse_explicit_dates(question)
    if parsed is None:
        return base
    start, end = parsed
    return base.with_dates(start, end)


def answer_question(db: Session, question: str) -> Dict[str, Any]:
    """Answer a business question from verified facts.

    Always returns a dict with a "status". It never raises for a bad question;
    it returns "unclear_question" or "insufficient_data" instead.
    """
    text = _normalize(question)
    if len(text) < 3:
        return {
            "question": question,
            "status": "unclear_question",
            "answer": "Please ask a fuller business question (at least 3 characters).",
            "metrics": {},
            "facts": [],
            "evidence": [],
            "assumptions": [],
            "gaps": [],
            "uncertainty": {"ranges": []},
            "limitations": [],
            "period": _period(),
            "note": UNSUPPORTED_HINT,
        }

    topic = _detect_topic(text)
    # Resolve the real dataset window now; the default period is replaced below.
    period = _period_for(db, Filters())
    limitations = [
        "Answers reflect the data in the database at the time of the request.",
        "Returns and cancelled orders are excluded from revenue and order counts.",
        "Amounts are as recorded; VentureX does not verify them against bank statements.",
    ]

    # "Why did revenue drop?" is a question about the revenue level. Strip the
    # leading "why/what caused" so the remaining text names the topic.
    # A comparison question needs a topic too ("compare last quarter to this quarter").
    if topic is None and COMPARISON_HINTS.search(text):
        topic = _detect_topic(re.sub(
            r"\b(compare|compared|comparison|versus|vs|against|difference|between)\b",
            " ",
            text,
            flags=re.IGNORECASE,
        )) or _detect_topic(text)

    if re.search(r"\bwhy\b", text, re.IGNORECASE) or re.search(r"\bwhat caused\b", text, re.IGNORECASE):
        stripped = re.sub(
            r"^\s*(why|what caused|why did|explain|explain why)\b[^?]{0,80}?[?:]?\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        stripped = re.sub(r"\b(decrease|drop|fall|falling|increase|grow|growth)\b", " revenue ", stripped, flags=re.IGNORECASE)
        topic = _detect_topic(stripped) or _detect_topic(text)

    if topic is None:
        return {
            "question": question,
            "status": "unclear_question",
            "answer": (
                "I could not tell which part of the business this question is about. "
                "Try asking about revenue, orders, customers, products, cities, payments, "
                "expenses or marketing campaigns."
            ),
            "metrics": {},
            "facts": [],
            "evidence": [],
            "assumptions": [],
            "gaps": [],
            "uncertainty": {"ranges": []},
            "limitations": limitations,
            "period": period,
            "note": UNSUPPORTED_HINT,
        }

    # Forecast questions need a real model, not a heuristic.
    if FORECAST_HINTS.search(text) and topic in {"revenue", "orders", "product"}:
        return _forecast_unavailable(question, topic, period, limitations)

    # Honour an explicit period named in the question. Without one this is
    # the default dataset window.
    filters = _filters_with_question_dates(question, Filters())
    period = _period_for(db, filters)

    # If the requested window has no completed, non-returned orders, the
    # correct answer is insufficient data, not an answer built from zeros plus
    # figures from other scopes. Check the core revenue/orders scope first.
    if topic in {"revenue", "orders"}:
        from app.facts import order_count_fact as _order_count_fact

        _orders = _order_count_fact(db, filters)
        if int(_orders.value or 0) == 0:
            return insufficient(
                "No completed, non-returned orders in the selected period.",
                "completed orders in the selected date range",
                period=period,
            ) | {
                "question": question,
                "limitations": limitations,
                "note": UNSUPPORTED_HINT,
            }

    # "Why..." questions are answered with observed drivers, never a cause claim.
    is_why = bool(re.search(r"\bwhy\b|\bwhat caused\b|\bexplain\b", text, re.IGNORECASE))

    try:
        if is_why:
            facts = core_facts(db, filters)
            if not facts:
                raise InsufficientData("No measurable facts in this scope.", "completed orders")
            return _answer_why(question, facts, period=period, limitations=limitations)

        if topic == "coverage":
            fact = get_fact(db, "data.coverage", filters)
            return _answer_with_facts(question, [fact], period=period, limitations=limitations)

        if topic == "customer":
            return _answer_customer_question(db, question, filters, period, limitations)

        if topic == "product":
            fact = get_fact(db, "revenue.by_product", filters)
            return _answer_with_facts(question, [fact], period=period, limitations=limitations)

        if topic == "city":
            fact = get_fact(db, "revenue.by_city", filters)
            return _answer_with_facts(question, [fact], period=period, limitations=limitations)

        if topic == "payment":
            fact = get_fact(db, "payments.coverage", filters)
            return _answer_with_facts(question, [fact], period=period, limitations=limitations)

        if topic == "expense":
            fact = get_fact(db, "expenses.coverage", filters)
            return _answer_with_facts(question, [fact], period=period, limitations=limitations)

        if topic == "marketing":
            fact = get_fact(db, "marketing.performance", filters)
            return _answer_with_facts(question, [fact], period=period, limitations=limitations)

        # revenue / orders: use the full core fact set so the answer can mention
        # related figures without a second query.
        facts = core_facts(db, filters)
        if not facts:
            raise InsufficientData("No measurable facts in this scope.", "completed orders")
        return _answer_with_facts(question, facts, period=period, limitations=limitations)

    except InsufficientData as exc:
        return insufficient(exc.reason, exc.required, period=period) | {
            "question": question,
            "limitations": limitations,
            "note": UNSUPPORTED_HINT,
        }


def _forecast_unavailable(
    question: str,
    topic: str,
    period: Dict[str, str],
    limitations: Sequence[str],
) -> Dict[str, Any]:
    """A forecast question with no ready model is not answered by a guess."""
    return {
        "question": question,
        "status": "insufficient_data",
        "answer": (
            "VentureX did not produce a forecast for this question because no forecast model "
            "is ready for the current data and scope. A forecast needs a trained model and "
            "enough history, and this request did not meet those conditions."
        ),
        "metrics": {},
        "facts": [],
        "evidence": [],
        "assumptions": [],
        "gaps": [
            "No forecast model was ready for this scope.",
            "A forecast also needs a defined horizon and a training window.",
        ],
        "uncertainty": {"ranges": [], "note": "No range was estimated because no forecast was produced."},
        "limitations": list(limitations),
        "period": period,
        "required": "a trained forecast model and sufficient history",
        "note": UNSUPPORTED_HINT,
    }


def _answer_customer_question(
    db: Session,
    question: str,
    filters: Filters,
    period: Dict[str, str],
    limitations: Sequence[str],
) -> Dict[str, Any]:
    """Answer customer questions. Uses the churn model only when it is ready."""
    text = question.lower()

    # Churn / retention: model first, and no model means no answer.
    if CHURN_HINTS.search(text):
        meta = load_metadata("churn")
        if meta is None or meta.get("status") != "ready":
            return {
                "question": question,
                "status": "insufficient_data",
                "answer": (
                    "VentureX did not estimate churn for this question because the churn model "
                    "is not ready for the current data. It did not use a guessing heuristic."
                ),
                "metrics": {},
                "facts": [],
                "evidence": [],
                "assumptions": [],
                "gaps": [
                    "The churn model has no ready artifact for this scope.",
                    "Churn labels need a definition and a horizon; neither was available.",
                ],
                "uncertainty": {"ranges": [], "note": "No range was estimated."},
                "limitations": list(limitations),
                "period": period,
                "required": "a trained churn model with a stated label and horizon",
                "note": UNSUPPORTED_HINT,
            }
        result = predict_churn(db)
        if result.get("status") != "ready":
            return {
                "question": question,
                "status": "insufficient_data",
                "answer": "The churn model is not ready, so no churn estimate was produced.",
                "metrics": {},
                "facts": [],
                "evidence": [],
                "assumptions": [],
                "gaps": ["The churn model did not return a ready result."],
                "uncertainty": {"ranges": []},
                "limitations": list(limitations),
                "period": period,
                "required": "a ready churn model",
                "note": UNSUPPORTED_HINT,
            }
        predictions = result.get("predictions") or []
        high = [p for p in predictions if p.get("risk_category") == "High"]
        metrics = {
            "customers_scored": len(predictions),
            "high_risk_customers": len(high),
            "model": result.get("model"),
            "model_metrics": result.get("evaluation"),
        }
        top = sorted(high, key=lambda p: float(p.get("churn_probability", 0)), reverse=True)[:5]
        lines = [
            f"The churn model scored {len(predictions)} customers and flagged {len(high)} as high risk."
        ]
        if top:
            lines.append(
                "Highest risk: "
                + "; ".join(
                    f"{p.get('name') or p.get('customer_id')} ({float(p.get('churn_probability', 0)):.1%})"
                    for p in top
                )
                + "."
            )
        lines.append(
            "Risk is a model output, not a certainty. It should be reviewed with the business before action."
        )
        return {
            "question": question,
            "status": "answered",
            "answer": " ".join(lines),
            "metrics": metrics,
            "facts": [],
            "evidence": [
                f"Model: {result.get('model')} trained at {result.get('trained_at')}.",
                "Risk categories come from the model's score and its stored cut points.",
            ],
            "assumptions": [
                "The label is no completed, non-returned order in the horizon after the feature cutoff.",
                "The model was trained on this dataset and may not transfer to another business.",
            ],
            "gaps": list(result.get("data_limitations") or []),
            "uncertainty": {
                "ranges": [],
                "note": "Per-customer probabilities are model outputs; no confidence interval is provided.",
            },
            "limitations": list(limitations),
            "period": period,
            "note": "This answer uses a trained model stored by VentureX. It did not change the model.",
        }

    # Otherwise, a factual statement about customers in scope.
    try:
        fact = get_fact(db, "customers.count", filters)
    except InsufficientData:
        return insufficient("No customer data is available.", "customer records", period=period) | {
            "question": question,
            "limitations": list(limitations),
            "note": UNSUPPORTED_HINT,
        }
    return _answer_with_facts(question, [fact], period=period, limitations=limitations)


def _period_for(db: Session, filters: Filters) -> Dict[str, str]:
    start, end = data_range(db, filters)
    return {"start": start.isoformat(), "end": end.isoformat()}


def detect_anomalies(db: Session) -> Dict[str, Any]:
    """Detect statistical outliers in daily revenue.

    This is an outlier scan, not a forecast and not a cause analysis. It uses
    a 2-sigma / 3-sigma rule on completed, non-returned daily revenue and
    reports the method so the result can be reproduced.
    """
    start, end = data_range(db, Filters())
    filters = Filters().with_dates(start, end)
    rows = (
        db.execute(
            select(func.date(Order.order_date).label("day"), func.sum(Order.order_value).label("revenue"))
            .where(Order.status == "completed", Order.is_return == 0)
            .where(func.date(Order.order_date) >= start.isoformat(), func.date(Order.order_date) <= end.isoformat())
            .group_by(func.date(Order.order_date))
            .order_by(func.date(Order.order_date))
        )
        .all()
    )
    if len(rows) < 10:
        return {
            "status": "insufficient_data",
            "anomalies": [],
            "reason": "At least 10 days of revenue are needed for an outlier scan.",
            "required": "more completed order days",
            "period": {"start": start.isoformat(), "end": end.isoformat()},
        }

    values = [float(r[1] or 0) for r in rows]
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    std = variance ** 0.5
    if std == 0:
        return {
            "status": "answered",
            "anomalies": [],
            "method": "2/3 sigma on daily revenue",
            "mean": round(mean, 2),
            "std": 0.0,
            "note": "Daily revenue is constant; no outliers exist.",
            "period": {"start": start.isoformat(), "end": end.isoformat()},
        }

    anomalies = []
    for row, value in zip(rows, values):
        z = (value - mean) / std
        if abs(z) > 2:
            anomalies.append(
                {
                    "date": str(row[0])[:10],
                    "revenue": round(value, 2),
                    "z_score": round(z, 2),
                    "severity": "high" if abs(z) > 3 else "medium",
                    "type": "revenue_spike" if value > mean else "revenue_drop",
                }
            )
    return {
        "status": "answered",
        "anomalies": anomalies,
        "method": "2/3 sigma on daily revenue (completed, non-returned orders)",
        "mean": round(mean, 2),
        "std": round(std, 2),
        "days_scanned": len(values),
        "note": (
            "Outliers are statistical deviations, not proven causes. Check the underlying "
            "orders before acting."
        ),
        "period": {"start": start.isoformat(), "end": end.isoformat()},
    }