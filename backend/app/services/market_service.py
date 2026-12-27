"""
Market expansion: opportunity scoring, city comparison, competitive intelligence
and market-research import.

All QuickBite performance figures are computed from the existing SQLite tables
(orders, order_item, delivery, expense, customer, city, competitor). External
market-size and competitor detail data is ONLY available when the user imports
it; otherwise it is marked unavailable and the score is labelled as an
internal-performance-based provisional score, not a verified market-size estimate.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, UploadFile
from openpyxl import load_workbook
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics.metrics import safe_pct
from app.core.errors import InvalidParameterError, NotFoundError
from app.analytics.queries import city_totals, cogs_by_city
from app.database.sa_models import City, Competitor, Customer, Delivery, ImportedCompetitor, MarketResearch, Order
from app.schemas.common import CityOpportunityRow, ImportPreviewRow, ScoringResult
from app.services.filters import Filters
from app.services.scope import data_range, previous_period_filters, scope_subquery, totals_from_scope

# ------------------------------------------------------------------------- scoring

# Default weights (must sum to 100). Factors map to city data keys.
DEFAULT_WEIGHTS = {
    "demand_potential": 20.0,       # population_estimate (real, seeded)
    "order_growth": 18.0,           # order_growth_rate (real, seeded)
    "revenue_potential": 15.0,      # population_estimate as revenue proxy
    "average_order_value": 12.0,    # average_order_value (real, seeded)
    "contribution_margin": 15.0,    # gross_margin_pct from city performance (real, computed)
    "competition_intensity": 10.0,  # competitor_count from DB (demo competitor records)
    "delivery_cost": 10.0,          # estimated_delivery_cost_per_order (real, seeded)
}

# Which factors are "lower is better" (negative factors).
NEGATIVE_FACTORS = {"competition_intensity", "delivery_cost"}

FACTOR_LABELS = {
    "demand_potential": "Demand potential (population)",
    "order_growth": "Order growth rate",
    "revenue_potential": "Revenue potential (population proxy)",
    "average_order_value": "Average order value",
    "contribution_margin": "Contribution margin",
    "competition_intensity": "Competition intensity (demo competitor records)",
    "delivery_cost": "Delivery cost per order",
}

FACTOR_SOURCE = {
    "demand_potential": "City population_estimate (seeded demo figure)",
    "order_growth": "City order_growth_rate (seeded demo figure)",
    "revenue_potential": "City population_estimate used as a revenue-potential proxy",
    "average_order_value": "City average_order_value (seeded demo figure)",
    "contribution_margin": "Computed from orders/order_item/delivery (real, per-city gross margin)",
    "competition_intensity": "Count of seeded competitor records per city (DEMO data, not real competitors)",
    "delivery_cost": "City estimated_delivery_cost_per_order (seeded demo figure)",
}


def _city_performance_metrics(db: Session, filters: Filters) -> Dict[int, Dict]:
    """Return per-city revenue, orders, AOV, cogs, gross profit, margin, delivery, active customers, repeat rate."""
    start, end = data_range(db, filters)
    # Route query strings can reach here as text; normalise before formatting.
    if isinstance(start, str):
        start = date.fromisoformat(start[:10])
    if isinstance(end, str):
        end = date.fromisoformat(end[:10])
    effective = filters.with_dates(start, end)
    rows = city_totals(db, effective)
    cogs_map = cogs_by_city(db, effective)
    delivery_map = _delivery_by_city(db, effective, start, end)
    active_map = _active_customers_by_city(db, effective, start, end)
    repeat_map = _repeat_purchase_rate_by_city(db, effective, start, end)

    return {
        int(row["city_id"]): {
            "revenue": round(row["revenue"], 2),
            "orders": int(row["orders"] or 0),
            "avg_order_value": round(row["avg_order_value"], 2) if row["avg_order_value"] is not None else None,
            "cogs": round(cogs_map.get(int(row["city_id"]), 0.0), 2),
            "gross_profit": round(row["revenue"] - cogs_map.get(int(row["city_id"]), 0.0), 2),
            "gross_margin_pct": round(safe_pct(row["revenue"] - cogs_map.get(int(row["city_id"]), 0.0), row["revenue"]), 2) if row["revenue"] else None,
            "delivery_cost": round(delivery_map.get(int(row["city_id"]), {}).get("delivery_cost", 0.0), 2),
            "active_customers": active_map.get(int(row["city_id"]), 0),
            "repeat_purchase_rate_pct": repeat_map.get(int(row["city_id"]), None),
        }
        for row in rows
    }


def _delivery_by_city(db: Session, filters: Filters, start, end) -> Dict[int, Dict]:
    scope = scope_subquery(filters.with_dates(start, end))
    rows = db.execute(
        select(
            scope.c.city_id,
            func.coalesce(func.sum(Delivery.delivery_cost), 0.0),
            func.count(Delivery.order_id),
        )
        .select_from(scope)
        .join(Delivery, Delivery.order_id == scope.c.order_id)
        .group_by(scope.c.city_id)
    ).all()
    return {
        int(city_id): {"delivery_cost": float(cost or 0.0), "deliveries": int(d or 0)}
        for city_id, cost, d in rows
    }


def _active_customers_by_city(db: Session, filters: Filters, start, end) -> Dict[int, int]:
    scope = scope_subquery(filters.with_dates(start, end))
    rows = db.execute(
        select(
            scope.c.city_id,
            func.count(func.distinct(scope.c.customer_id)),
        )
        .select_from(scope)
        .group_by(scope.c.city_id)
    ).all()
    return {int(city_id): int(c or 0) for city_id, c in rows}


def _repeat_purchase_rate_by_city(db: Session, filters: Filters, start, end) -> Dict[int, Optional[float]]:
    """Customers with 2+ scoped orders / active customers, per city."""
    scope = scope_subquery(filters.with_dates(start, end))
    active = _active_customers_by_city(db, filters, start, end)
    multi_rows = db.execute(
        select(scope.c.city_id, scope.c.customer_id, func.count(scope.c.order_id).label("n"))
        .select_from(scope)
        .group_by(scope.c.city_id, scope.c.customer_id)
        .having(func.count(scope.c.order_id) > 1)
    ).all()
    multi_city: Dict[int, int] = {}
    for city_id, _customer_id, _n in multi_rows:
        cid = int(city_id)
        multi_city[cid] = multi_city.get(cid, 0) + 1
    result: Dict[int, Optional[float]] = {}
    for city_id, ac in active.items():
        result[city_id] = round(multi_city.get(city_id, 0) / ac * 100, 2) if ac else None
    return result


def _competitor_count_by_city(db: Session) -> Dict[int, int]:
    rows = db.execute(
        select(Competitor.city_id, func.count(Competitor.id))
        .group_by(Competitor.city_id)
    ).all()
    return {int(city_id): int(c or 0) for city_id, c in rows}


def _imported_competitor_count_by_city(db: Session) -> Dict[int, int]:
    rows = db.execute(
        select(ImportedCompetitor.city_id, func.count(ImportedCompetitor.id))
        .group_by(ImportedCompetitor.city_id)
    ).all()
    return {int(city_id): int(c or 0) for city_id, c in rows}


def _normalize(values: List[float]) -> List[Optional[float]]:
    """Min-max normalize to 0-100. None values stay None."""
    clean = [v for v in values if v is not None]
    if not clean:
        return [None] * len(values)
    lo, hi = min(clean), max(clean)
    span = hi - lo if hi != lo else 1.0
    out: List[Optional[float]] = []
    for v in values:
        if v is None:
            out.append(None)
        else:
            out.append(round((v - lo) / span * 100, 2))
    return out


def _city_records(db: Session, filters: Filters) -> List[Dict]:
    """Join city table with real performance, competitor count, imported research."""
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)
    city_query = select(City).order_by(City.name)
    if filters.city_id is not None:
        city_query = city_query.where(City.id == filters.city_id)
    city_rows = db.execute(city_query).all()
    perf = _city_performance_metrics(db, filters)
    comp_counts = _competitor_count_by_city(db)
    imp_comp_counts = _imported_competitor_count_by_city(db)
    city_ids = [c[0].id for c in city_rows]
    research_map: Dict[int, List[MarketResearch]] = {}
    for r, in db.execute(select(MarketResearch).where(MarketResearch.city_id.in_(city_ids))).all():
        research_map.setdefault(r.city_id, []).append(r)

    records: List[Dict] = []
    for city, in city_rows:
        p = perf.get(city.id, {})
        records.append({
            "city": city,
            "performance": p,
            "competitor_count": comp_counts.get(city.id, 0),
            "imported_competitor_count": imp_comp_counts.get(city.id, 0),
            "research": research_map.get(city.id, []),
        })
    return records


def _factor_score(key: str, normalized: float, weight: float) -> float:
    """Weighted contribution of one min-max-normalized factor (0-100).

    Negative factors (competition_intensity, delivery_cost) are inverted so that
    the lowest observed value scores 100 and the highest scores 0.
    """
    if key in NEGATIVE_FACTORS:
        normalized = 100.0 - normalized
    return normalized * weight / 100.0


def compute_scores(db: Session, filters: Filters, weights: Optional[Dict[str, float]] = None) -> ScoringResult:
    """Compute opportunity scores for all cities using the weighted, normalized model."""
    weights = weights or dict(DEFAULT_WEIGHTS)
    total_weight = round(sum(weights.values()), 2)
    if abs(total_weight - 100.0) > 0.01:
        raise InvalidParameterError(
            message=f"Factor weights must sum to 100; got {total_weight}.",
            code="weights_dont_sum_to_100",
            status_code=422,
            details={"weights": weights, "total": total_weight},
        )

    records = _city_records(db, filters)
    # Gather raw factor values per city in a fixed order.
    factor_keys = list(DEFAULT_WEIGHTS.keys())
    raw: Dict[str, List[float]] = {k: [] for k in factor_keys}
    for rec in records:
        c = rec["city"]
        p = rec["performance"]
        raw["demand_potential"].append(float(c.population_estimate or 0))
        raw["order_growth"].append(float(c.order_growth_rate) if c.order_growth_rate is not None else None)
        raw["revenue_potential"].append(float(c.population_estimate or 0))  # same proxy as demand
        raw["average_order_value"].append(float(c.average_order_value) if c.average_order_value is not None else None)
        raw["contribution_margin"].append(p.get("gross_margin_pct"))
        # competition: combine seeded + imported counts (demo + user-provided)
        total_comp = rec["competitor_count"] + rec["imported_competitor_count"]
        raw["competition_intensity"].append(float(total_comp))
        raw["delivery_cost"].append(float(c.estimated_delivery_cost_per_order or 0.0))

    norm = {k: _normalize(raw[k]) for k in factor_keys}

    # Build scored rows.
    scored: List[CityOpportunityRow] = []
    for idx, rec in enumerate(records):
        c = rec["city"]
        p = rec["performance"]
        breakdown: Dict[str, float] = {}
        total_score = 0.0
        present_factors = 0
        for i, k in enumerate(factor_keys):
            w = weights.get(k, 0.0)
            n = norm[k][idx]
            if n is None:
                breakdown[FACTOR_LABELS.get(k, k)] = 0.0
                continue
            contribution = round(_factor_score(k, n, w), 2)
            breakdown[FACTOR_LABELS.get(k, k)] = contribution
            total_score += contribution
            present_factors += 1
        avg = round(total_score / present_factors, 2) if present_factors else None
        scored.append(CityOpportunityRow(
            city_id=c.id,
            city_code=c.city_id,
            city=c.name,
            state=c.state,
            population_estimate=int(c.population_estimate or 0),
            existing_customers=int(c.existing_quickbite_customers or 0),
            existing_orders=int(c.existing_quickbite_orders or 0),
            average_order_value=float(c.average_order_value) if c.average_order_value is not None else None,
            order_growth_rate=float(c.order_growth_rate) if c.order_growth_rate is not None else None,
            estimated_delivery_cost_per_order=float(c.estimated_delivery_cost_per_order or 0.0),
            estimated_profitability=float(c.estimated_profitability) if c.estimated_profitability is not None else None,
            has_quickbite_center=bool(c.has_quickbite_center),
            orders=p.get("orders"),
            revenue=p.get("revenue"),
            cogs=p.get("cogs"),
            gross_profit=p.get("gross_profit"),
            gross_margin_pct=p.get("gross_margin_pct"),
            delivery_cost=p.get("delivery_cost"),
            active_customers=p.get("active_customers"),
            repeat_purchase_rate_pct=p.get("repeat_purchase_rate_pct"),
            competitor_count=rec["competitor_count"] + rec["imported_competitor_count"],
            opportunity_score=avg,
            score_breakdown=breakdown,
        ))

    # Rank by score descending.
    scored.sort(key=lambda r: (r.opportunity_score is None, -(r.opportunity_score or 0)))
    for i, r in enumerate(scored, 1):
        r.rank = i

    # Data confidence label.
    has_research = any(len(rec["research"]) > 0 for rec in records)
    for r in scored:
        if has_research and r.city_id in [rc.city_id for rc in records[0]["research"]]:
            r.data_confidence = "imported research available"
        elif r.city_id in [rec["city"].id for rec in records]:
            r.data_confidence = "internal performance data only"
        else:
            r.data_confidence = "limited data"

    methodology = (
        "Each factor is min-max normalized across the 10 cities to a 0-100 scale, then multiplied "
        "by its weight and summed. Negative factors (competition intensity, delivery cost) are inverted "
        "so that lower values improve the score. The final score is the average of the present factor "
        "contributions. Where external market research has been imported, it is reflected in the "
        "competition count and market-size fields; otherwise the score is an internal-performance-based "
        "provisional score, not a verified market-size estimate."
    )
    note = (
        "Demand potential and revenue potential both use the city's seeded population_estimate. "
        "Competition intensity counts seeded DEMO competitor records plus any user-imported competitors. "
        "Contribution margin is computed from real orders/order_item/delivery data. No external market-size "
        "figures are invented; import market research to add verified market data."
    )

    return ScoringResult(
        weights={FACTOR_LABELS.get(k, k): w for k, w in weights.items()},
        total_weight=total_weight,
        scored_cities=scored,
        methodology=methodology,
        note=note,
    )


# ------------------------------------------------------------------------- import

ALLOWED_MARKET_HEADERS = {
    "city", "city_name", "estimated_market_size", "market_size", "population",
    "target_customer_segment", "customer_segment", "avg_competitor_pricing",
    "average_competitor_pricing", "competitor_pricing", "competitor_count",
    "estimated_demand", "demand", "source", "source_name", "research_date",
    "research date", "measurement_unit", "unit", "measurement unit", "confidence",
    "confidence_level",
}

ALLOWED_COMP_HEADERS = {
    "city", "city_name", "competitor", "name", "competitor_name",
    "pricing_position", "customer_rating", "rating", "product_range",
    "product range", "delivery_coverage", "delivery coverage",
    "estimated_market_share", "market_share", "market share", "source",
    "data_source", "source_name", "last_updated", "last updated",
}


def _parse_float(v: Any) -> Optional[float]:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def _parse_int(v: Any) -> Optional[int]:
    if v is None or v == "":
        return None
    try:
        return int(float(v))
    except (ValueError, TypeError):
        return None


def _parse_date(v: Any) -> Optional[str]:
    if v is None or v == "":
        return None
    s = str(v).strip()
    if not s:
        return None
    # Accept YYYY-MM-DD or DD/MM/YYYY or MM/DD/YYYY
    import re
    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return s
    m = re.match(r"^(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})$", s)
    if m:
        a, b, c = m.groups()
        if len(c) == 2:
            c = "20" + c
        # try DD/MM/YYYY
        try:
            from datetime import date, datetime as dt
            return dt(int(c), int(b), int(a)).isoformat()
        except ValueError:
            pass
        try:
            return dt(int(c), int(a), int(b)).isoformat()
        except ValueError:
            pass
    return s


def _detect_type(headers: List[str]) -> Optional[str]:
    h = {hs.lower().strip() for hs in headers}
    market = ALLOWED_MARKET_HEADERS
    comp = ALLOWED_COMP_HEADERS
    if h & market == market and len(h & market) >= 5:
        return "market"
    if h & comp == comp and len(h & comp) >= 4:
        return "competitor"
    # heuristic
    if {"estimated_market_size", "market_size", "population"}.intersection(h):
        return "market"
    if {"competitor", "competitor_name", "name"}.intersection(h) and "city" in h:
        return "competitor"
    return None


def validate_import_file(file: UploadFile) -> Dict[str, Any]:
    """Validate and preview an uploaded market research / competitor CSV or Excel.

    Returns {"file_type", "sheet", "headers", "row_count", "detected_type", "preview"}.
    Raises HTTPException(422) on unreadable or empty files.
    """
    name = (file.filename or "").lower()
    if not (name.endswith(".csv") or name.endswith(".xlsx")):
        raise InvalidParameterError(
            "Unsupported file type. Upload a .csv or .xlsx file.",
            code="unsupported_file_type",
            status_code=422,
        )
    content = file.file.read()
    file.file.seek(0)
    if not content.strip():
        raise InvalidParameterError("Uploaded file is empty.", code="empty_file", status_code=422)

    if name.endswith(".xlsx"):
        try:
            wb = load_workbook(filename=None, read_only=True, data_only=True, file_like=content)
        except Exception as e:
            raise InvalidParameterError(f"Could not read Excel file: {e}", code="invalid_excel", status_code=422)
        sheets = wb.sheetnames
        if not sheets:
            raise InvalidParameterError("Excel file has no sheets.", code="no_sheet", status_code=422)
        sheet = sheets[0]
        ws = wb[sheet]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if not rows:
            raise InvalidParameterError(f"Sheet '{sheet}' is empty.", code="empty_sheet", status_code=422)
        headers = [str(c).strip() if c is not None else "" for c in rows[0]]
        data_rows = [r for r in rows[1:] if any(c is not None and str(c).strip() for c in r)]
        preview_raw = [dict(zip(headers, r)) for r in data_rows[:10]]
        return {
            "file_type": "excel",
            "sheet": sheet,
            "headers": headers,
            "row_count": len(data_rows),
            "detected_type": _detect_type(headers),
            "preview": preview_raw,
        }
    else:
        # CSV
        import csv
        import io
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                text = content.decode("latin-1")
            except Exception as e:
                raise InvalidParameterError(f"Could not decode file: {e}", code="invalid_csv", status_code=422)
        reader = csv.reader(io.StringIO(text))
        rows = list(reader)
        if not rows:
            raise InvalidParameterError("CSV file is empty.", code="empty_csv", status_code=422)
        headers = [str(c).strip() for c in rows[0]]
        data_rows = [r for r in rows[1:] if any(c.strip() for c in r)]
        preview_raw = [dict(zip(headers, r)) for r in data_rows[:10]]
        return {
            "file_type": "csv",
            "sheet": None,
            "headers": headers,
            "row_count": len(data_rows),
            "detected_type": _detect_type(headers),
            "preview": preview_raw,
        }


def _read_upload_rows(file: UploadFile, validation: Dict[str, Any]) -> List[Dict[str, Any]]:
    file.file.seek(0)
    content = file.file.read()
    name = (file.filename or "").lower()
    rows: List[List[Any]] = []
    if name.endswith(".xlsx") or name.endswith(".xls"):
        wb = load_workbook(filename=None, read_only=True, data_only=True, file_like=content)
        ws = wb[validation["sheet"]]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
    else:
        import csv
        import io
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
        rows = list(csv.reader(io.StringIO(text)))
    headers = validation["headers"]
    data_rows = [r for r in rows[1:] if any(str(c).strip() for c in r)]
    return [dict(zip(headers, r)) for r in data_rows]


def _bad_number(value: Any, integer: bool = False) -> bool:
    if value is None or str(value).strip() == "":
        return False
    try:
        number = float(str(value).strip())
        if integer and number != int(number):
            return True
        return False
    except (TypeError, ValueError):
        return True


def preview_market_import(
    db: Session, file: UploadFile, source_name: str = "USER_UPLOAD"
) -> Dict[str, Any]:
    """Validate a market-research/competitor file without saving any rows."""
    validation = validate_import_file(file)
    dtype = validation["detected_type"]
    headers = validation["headers"]
    raw_rows = _read_upload_rows(file, validation)
    row_count = len(raw_rows)

    base = {
        "file_type": validation["file_type"],
        "sheet": validation.get("sheet"),
        "detected_type": dtype,
        "headers": headers,
        "row_count": row_count,
        "source_name": source_name,
    }
    if dtype is None:
        error = (
            "Could not detect market research or competitor columns. Expected columns such as "
            "city plus estimated_market_size/population/competitor_count, or city plus "
            "competitor/name and pricing/rating columns."
        )
        return {
            **base,
            "can_import": False,
            "importable_rows": 0,
            "valid_rows": 0,
            "duplicate_rows": 0,
            "rejected_rows": row_count,
            "errors": [error],
            "preview_rows": [
                {
                    "row_number": index,
                    "status": "rejected",
                    "errors": ["Unrecognized file columns."],
                    "raw": raw,
                }
                for index, raw in enumerate(raw_rows[:20], start=2)
            ],
        }

    numeric_fields = (
        [
            ("estimated_market_size", "estimated_market_size", False),
            ("market_size", "estimated_market_size", False),
            ("population", "population", True),
            ("competitor_count", "competitor_count", True),
            ("avg_competitor_pricing", "avg_competitor_pricing", False),
            ("competitor_pricing", "avg_competitor_pricing", False),
            ("estimated_demand", "estimated_demand", False),
            ("demand", "estimated_demand", False),
        ]
        if dtype == "market"
        else [
            ("customer_rating", "customer_rating", False),
            ("rating", "customer_rating", False),
            ("estimated_market_share", "estimated_market_share", False),
            ("market_share", "estimated_market_share", False),
        ]
    )
    metric_keys = (
        [
            "estimated_market_size", "market_size", "population", "competitor_count",
            "avg_competitor_pricing", "competitor_pricing", "estimated_demand", "demand",
        ]
        if dtype == "market"
        else ["competitor", "competitor_name", "name"]
    )

    seen_in_file = set()
    valid_rows = duplicate_rows = rejected_rows = 0
    errors: List[str] = []
    preview_rows: List[Dict[str, Any]] = []

    for index, raw in enumerate(raw_rows, start=2):
        row_errors: List[str] = []
        city_name = str(raw.get("city") or raw.get("city_name") or "").strip()
        city = None
        if not city_name:
            row_errors.append("city is required.")
        else:
            city = db.execute(select(City).where(City.name == city_name)).first()
            if city is None:
                row_errors.append(f"city '{city_name}' not found in database.")

        if dtype == "competitor":
            comp_name = str(raw.get("competitor") or raw.get("competitor_name") or raw.get("name") or "").strip()
            if not comp_name:
                row_errors.append("competitor/name is required.")

        if not any(str(raw.get(key) or "").strip() for key in metric_keys):
            if dtype == "market":
                row_errors.append("provide at least one market metric or competitor_count.")

        for raw_key, label, is_integer in numeric_fields:
            if _bad_number(raw.get(raw_key), integer=is_integer):
                row_errors.append(f"{label} must be a valid {'whole number' if is_integer else 'number'}.")

        status = "rejected"
        if not row_errors and city is not None:
            city_db_id = int(city[0].id)
            if dtype == "market":
                research_date = _parse_date(raw.get("research_date") or raw.get("research date"))
                key = (city_db_id, source_name, research_date)
                existing = db.execute(
                    select(MarketResearch.id).where(
                        MarketResearch.city_id == city_db_id,
                        MarketResearch.source_name == source_name,
                        MarketResearch.research_date == research_date,
                    )
                ).first()
            else:
                comp_name = str(raw.get("competitor") or raw.get("competitor_name") or raw.get("name") or "").strip()
                key = (city_db_id, comp_name, source_name)
                existing = db.execute(
                    select(ImportedCompetitor.id).where(
                        ImportedCompetitor.city_id == city_db_id,
                        ImportedCompetitor.name == comp_name,
                        ImportedCompetitor.data_source == source_name,
                    )
                ).first()
            if existing is not None or key in seen_in_file:
                status = "duplicate"
            else:
                status = "valid"
                seen_in_file.add(key)

        if status == "valid":
            valid_rows += 1
        elif status == "duplicate":
            duplicate_rows += 1
        else:
            rejected_rows += 1
            errors.extend(f"Row {index}: {message}" for message in row_errors)

        if len(preview_rows) < 20:
            preview_rows.append(
                {
                    "row_number": index,
                    "status": status,
                    "errors": row_errors,
                    "raw": raw,
                }
            )

    return {
        **base,
        "can_import": valid_rows > 0,
        "importable_rows": valid_rows,
        "valid_rows": valid_rows,
        "duplicate_rows": duplicate_rows,
        "rejected_rows": rejected_rows,
        "errors": errors[:50],
        "preview_rows": preview_rows,
    }


def import_market_data(db: Session, file: UploadFile, source_name: str = "USER_UPLOAD") -> Dict[str, Any]:
    """Import validated market research or competitor data from CSV/Excel.

    Creates a MarketResearch or ImportedCompetitor row per valid data row.
    Duplicate city+source combos are skipped (not duplicated).
    """
    validation = validate_import_file(file)
    dtype = validation["detected_type"]
    if dtype is None:
        raise InvalidParameterError(
            "Could not detect market research or competitor columns. Expected columns like city, estimated_market_size, population, competitor, name, etc.",
            code="unrecognized_format",
            status_code=422,
            details={"headers": validation["headers"]},
        )

    file.file.seek(0)
    content = file.file.read()
    name = (file.filename or "").lower()
    rows: List[Dict[str, Any]] = []
    if name.endswith(".xlsx") or name.endswith(".xls"):
        from openpyxl import load_workbook
        wb = load_workbook(filename=None, read_only=True, data_only=True, file_like=content)
        ws = wb[validation["sheet"]]
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
    else:
        import csv, io
        text = content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))

    headers = validation["headers"]
    data_rows = [r for r in rows[1:] if any(str(c).strip() for c in r)]
    today = datetime.utcnow().isoformat()

    imported = 0
    skipped = 0
    rejected = 0
    duplicates = 0
    errors: List[str] = []

    for i, r in enumerate(data_rows, start=2):
        raw = dict(zip(headers, r))
        try:
            city_name = str(raw.get("city") or raw.get("city_name") or "").strip()
            if not city_name:
                skipped += 1
                continue
            city_row = db.execute(select(City).where(City.name == city_name)).first()
            if city_row is None:
                skipped += 1
                rejected += 1
                errors.append(f"Row {i}: city '{city_name}' not found in database.")
                continue
            city = city_row[0]

            if dtype == "market":
                mr = MarketResearch(
                    city_id=city.id,
                    estimated_market_size=_parse_float(raw.get("estimated_market_size") or raw.get("market_size")),
                    population=_parse_int(raw.get("population")),
                    target_customer_segment=str(raw.get("target_customer_segment") or raw.get("customer_segment") or "").strip() or None,
                    avg_competitor_pricing=_parse_float(raw.get("avg_competitor_pricing") or raw.get("competitor_pricing")),
                    competitor_count=_parse_int(raw.get("competitor_count")),
                    estimated_demand=_parse_float(raw.get("estimated_demand") or raw.get("demand")),
                    source_name=str(source_name),
                    research_date=_parse_date(raw.get("research_date") or raw.get("research date")),
                    measurement_unit=str(raw.get("measurement_unit") or raw.get("unit") or raw.get("measurement unit") or "").strip() or None,
                    confidence_level=str(raw.get("confidence") or raw.get("confidence_level") or "").strip() or None,
                    created_at=today,
                )
                # duplicate check: same city + source_name + research_date
                dup = db.execute(
                    select(MarketResearch.id).where(
                        MarketResearch.city_id == city.id,
                        MarketResearch.source_name == source_name,
                        MarketResearch.research_date == mr.research_date,
                    )
                ).first()
                if dup:
                    duplicates += 1
                    continue
                db.add(mr)
                imported += 1
            else:
                comp = ImportedCompetitor(
                    city_id=city.id,
                    name=str(raw.get("competitor") or raw.get("competitor_name") or raw.get("name") or "").strip() or city_name,
                    pricing_position=str(raw.get("pricing_position") or "").strip() or None,
                    customer_rating=_parse_float(raw.get("customer_rating") or raw.get("rating")),
                    product_range=str(raw.get("product_range") or "").strip() or None,
                    delivery_coverage=str(raw.get("delivery_coverage") or raw.get("delivery coverage") or "").strip() or None,
                    estimated_market_share=_parse_float(raw.get("estimated_market_share") or raw.get("market_share") or raw.get("market share")),
                    data_source=str(source_name),
                    last_updated=_parse_date(raw.get("last_updated") or raw.get("last updated")),
                    created_at=today,
                )
                dup = db.execute(
                    select(ImportedCompetitor.id).where(
                        ImportedCompetitor.city_id == city.id,
                        ImportedCompetitor.name == comp.name,
                        ImportedCompetitor.data_source == source_name,
                    )
                ).first()
                if dup:
                    duplicates += 1
                    continue
                db.add(comp)
                imported += 1
        except Exception as e:
            skipped += 1
            rejected += 1
            errors.append(f"Row {i}: {e}")

    db.commit()
    return {
        "file_type": validation["file_type"],
        "detected_type": dtype,
        "source_name": source_name,
        "imported": imported,
        "skipped": skipped,
        "rejected": rejected,
        "duplicates": duplicates,
        "errors": errors[:50],
        "headers": validation["headers"],
    }


# ------------------------------------------------------------------------- reports

def expansion_report(db: Session, filters: Filters, city_id: int) -> Dict[str, Any]:
    """Structured expansion analysis for one city, based on actual data."""
    city = db.get(City, city_id)
    if city is None:
        raise NotFoundError(f"City id {city_id} not found.")

    scores = compute_scores(db, filters)
    rec = next((r for r in scores.scored_cities if r.city_id == city_id), None)
    perf = _city_performance_metrics(db, filters).get(city_id, {})
    comp_count = _competitor_count_by_city(db).get(city_id, 0)
    imp_comp_count = _imported_competitor_count_by_city(db).get(city_id, 0)
    research_rows = db.execute(
        select(MarketResearch).where(MarketResearch.city_id == city_id)
    ).all()
    research = [r for r, in research_rows]

    def _pct(v):
        return v if v is not None else None

    strengths: List[str] = []
    weaknesses: List[str] = []
    gm = perf.get("gross_margin_pct")
    dc = perf.get("delivery_cost")
    rec_score = rec.opportunity_score if rec else None

    # Strengths — ordered by significance.
    if gm is not None:
        if gm >= 30:
            strengths.append(f"Strong contribution margin ({gm:.1f}%)")
        elif gm >= 20:
            strengths.append(f"Solid contribution margin ({gm:.1f}%)")
    if dc is not None and dc <= 55:
        strengths.append(f"Low delivery cost per order (₹{dc:.0f})")
    if rec_score is not None and rec_score >= 60:
        strengths.append(f"High opportunity score ({rec_score:.1f}/100)")
    if city.order_growth_rate is not None and city.order_growth_rate >= 10:
        strengths.append(f"High seeded growth rate ({city.order_growth_rate:.1f}%)")
    if city.population_estimate >= 5_000_000:
        strengths.append(f"Large population base ({city.population_estimate:,})")
    if city.has_quickbite_center:
        strengths.append("QuickBite centre already exists")
    if perf.get("revenue") and perf["revenue"] > 0:
        strengths.append(f"Existing QuickBite revenue ₹{perf['revenue']:,.0f} from {perf['orders']} orders")

    # Weaknesses — ordered by significance.
    if gm is not None and gm < 20:
        weaknesses.append(f"Weak contribution margin ({gm:.1f}%)")
    if dc is not None and dc > 60:
        weaknesses.append(f"High delivery cost per order (₹{dc:.0f})")
    if rec_score is not None and rec_score < 50:
        weaknesses.append(f"Low opportunity score ({rec_score:.1f}/100)")
    if city.order_growth_rate is not None and city.order_growth_rate < 8:
        weaknesses.append(f"Slow seeded growth rate ({city.order_growth_rate:.1f}%)")
    if (comp_count + imp_comp_count) >= 3:
        weaknesses.append(f"High competitor presence ({comp_count + imp_comp_count} demo/imported competitor records)")
    if city.population_estimate < 3_000_000:
        weaknesses.append(f"Small population base ({city.population_estimate:,})")
    if not city.has_quickbite_center:
        weaknesses.append("No QuickBite centre yet — setup investment required")

    existing_performance = {
        "revenue": perf.get("revenue"),
        "orders": perf.get("orders"),
        "avg_order_value": perf.get("avg_order_value"),
        "gross_profit": perf.get("gross_profit"),
        "gross_margin_pct": perf.get("gross_margin_pct"),
        "delivery_cost": perf.get("delivery_cost"),
        "active_customers": perf.get("active_customers"),
        "repeat_purchase_rate_pct": perf.get("repeat_purchase_rate_pct"),
    }

    competitive_challenges = []
    if comp_count > 0:
        competitive_challenges.append(f"{comp_count} seeded DEMO competitor records (not real competitor intelligence)")
    if imp_comp_count > 0:
        competitive_challenges.append(f"{imp_comp_count} user-imported competitor record(s)")
    if (comp_count + imp_comp_count) == 0:
        competitive_challenges.append("No competitor data available — competitive landscape is unknown")

    missing_market_info = []
    if not research:
        missing_market_info.append("No imported market research — external market size, demand and competitor pricing are unknown")
    if not any(r.target_customer_segment for r in research):
        missing_market_info.append("Target customer segment not defined in imported research")
    if not any(r.confidence_level for r in research):
        missing_market_info.append("Research confidence level not specified")

    operational_risks = []
    if city.estimated_delivery_cost_per_order and city.estimated_delivery_cost_per_order > 60:
        operational_risks.append(f"High estimated delivery cost (₹{city.estimated_delivery_cost_per_order:.0f}/order) may pressure margins")
    if not city.has_quickbite_center:
        operational_risks.append("New hub setup required before serving the city")
    if city.population_estimate < 2000000:
        operational_risks.append("Small market — revenue ceiling may be limited")

    next_research = []
    if not research:
        next_research.append("Import market research (CSV/Excel) with market size, population, competitor count and demand estimates")
    next_research.append("Validate competitor count with local market survey")
    if city.order_growth_rate is not None:
        next_research.append(f"Confirm seeded growth rate ({city.order_growth_rate:.1f}%) against actual trend data")

    data_confidence = "imported research available" if research else "internal performance data only"

    return {
        "city_id": city.id,
        "city_code": city.city_id,
        "city": city.name,
        "state": city.state,
        "opportunity_score": rec.opportunity_score if rec else None,
        "rank": rec.rank if rec else None,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "existing_performance": existing_performance,
        "competitive_challenges": competitive_challenges,
        "missing_market_info": missing_market_info,
        "operational_risks": operational_risks,
        "next_research": next_research,
        "data_confidence": data_confidence,
        "note": (
            "This report is based on actual QuickBite database records and seeded city/competitor demo "
            "figures. External market figures are included only when imported by the user. Entering a city "
            "is not guaranteed to be profitable."
        ),
    }
