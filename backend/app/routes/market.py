"""
Market expansion API.

Real DB-backed endpoints. External market data is available only when imported;
otherwise it is marked unavailable.

Endpoints
---------
GET  /api/market/overview
GET  /api/market/cities
GET  /api/market/city-opportunity
POST /api/market/calculate-scores
GET  /api/market/competitors
GET  /api/market/competitor-analysis
POST /api/market/import
GET  /api/market/imported-data
GET  /api/market/expansion-report/{city_id}
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db
from app.database.sa_models import City, Competitor, ImportedCompetitor, MarketResearch
from app.schemas.common import CityOpportunityRow, ExpansionReport, ImportedCompetitorRow, MarketResearchRow, ScoringResult
from app.services.filters import Filters
from app.services.market_service import (
    _city_performance_metrics,
    _competitor_count_by_city,
    _imported_competitor_count_by_city,
    compute_scores,
    expansion_report,
    import_market_data,
)

router = APIRouter(prefix="/market", tags=["market expansion"])


def _city_name_map(db: Session) -> Dict[int, str]:
    return {c.id: c.name for c in db.execute(select(City.id, City.name)).all()}


# ------------------------------------------------------------------------- overview

@router.get("/overview")
def market_overview(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    from app.services.scope import data_range
    filters = Filters(start_date=start_date, end_date=end_date)
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)

    perf = _city_performance_metrics(db, effective)
    comp_counts = _competitor_count_by_city(db)
    cities = [c for c, in db.execute(select(City).order_by(City.name)).all()]

    scores = compute_scores(db, filters)
    top = scores.scored_cities[0] if scores.scored_cities else None

    revenues = [p["revenue"] for p in perf.values() if p.get("revenue") is not None]
    margins = [p["gross_margin_pct"] for p in perf.values() if p.get("gross_margin_pct") is not None]

    research_ids = set(db.execute(select(MarketResearch.city_id)).scalars().all())
    needs_research = [
        {"city_id": c.id, "city": c.name, "reason": "no imported market research"}
        for c in cities
        if c.id not in research_ids and perf.get(c.id, {}).get("revenue", 0) < 200000
    ]

    kpis = {
        "cities_analysed": len(cities),
        "highest_opportunity_city": {"city": top.city if top else None, "score": top.opportunity_score if top else None},
        "average_opportunity_score": round(sum((r.opportunity_score or 0) for r in scores.scored_cities) / max(len(scores.scored_cities), 1), 2) if scores.scored_cities else None,
        "highest_revenue_city": {"city": max(((c.name, perf.get(c.id, {}).get("revenue") or 0) for c in cities), key=lambda x: x[1])[0] if cities else None, "revenue": max(revenues) if revenues else None},
        "highest_contribution_margin_city": {"city": max(((c.name, perf.get(c.id, {}).get("gross_margin_pct") or 0) for c in cities), key=lambda x: x[1])[0] if cities else None, "margin": max(margins) if margins else None},
        "cities_requiring_further_research": needs_research,
        "imported_market_research_records": int(db.execute(select(func.count(MarketResearch.id))).scalar() or 0),
        "imported_competitor_records": int(db.execute(select(func.count(ImportedCompetitor.id))).scalar() or 0),
    }

    return envelope(
        {
            "kpis": kpis,
            "top_opportunity_city": top.model_dump() if top else None,
            "scored_cities": [r.model_dump() for r in scores.scored_cities],
        },
        meta={"note": "Provisional opportunity scores are internal-performance-based and re-computed on each request. External market data is included only when imported."},
    )


# ------------------------------------------------------------------------- cities

@router.get("/cities")
def market_cities(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    from app.services.scope import data_range
    filters = Filters(start_date=start_date, end_date=end_date)
    start, end = data_range(db, filters)
    effective = filters.with_dates(start, end)

    perf = _city_performance_metrics(db, effective)
    comp_counts = _competitor_count_by_city(db)
    imp_comp_counts = _imported_competitor_count_by_city(db)
    city_names = _city_name_map(db)

    research_map: Dict[int, List[MarketResearch]] = {}
    city_ids = [c[0].id for c in db.execute(select(City).order_by(City.name)).all()]
    for r, in db.execute(select(MarketResearch).where(MarketResearch.city_id.in_(city_ids))).all():
        research_map.setdefault(r.city_id, []).append(r)

    rows = [
        {
            "city_id": c.id,
            "city_code": c.city_id,
            "city": c.name,
            "state": c.state,
            "population_estimate": int(c.population_estimate or 0),
            "existing_customers": int(c.existing_quickbite_customers or 0),
            "existing_orders": int(c.existing_quickbite_orders or 0),
            "average_order_value": float(c.average_order_value) if c.average_order_value is not None else None,
            "order_growth_rate": float(c.order_growth_rate) if c.order_growth_rate is not None else None,
            "estimated_delivery_cost_per_order": float(c.estimated_delivery_cost_per_order or 0.0),
            "estimated_profitability": float(c.estimated_profitability) if c.estimated_profitability is not None else None,
            "has_quickbite_center": bool(c.has_quickbite_center),
            "orders": perf.get(c.id, {}).get("orders"),
            "revenue": perf.get(c.id, {}).get("revenue"),
            "cogs": perf.get(c.id, {}).get("cogs"),
            "gross_profit": perf.get(c.id, {}).get("gross_profit"),
            "gross_margin_pct": perf.get(c.id, {}).get("gross_margin_pct"),
            "delivery_cost": perf.get(c.id, {}).get("delivery_cost"),
            "active_customers": perf.get(c.id, {}).get("active_customers"),
            "repeat_purchase_rate_pct": perf.get(c.id, {}).get("repeat_purchase_rate_pct"),
            "competitor_count": comp_counts.get(c.id, 0) + imp_comp_counts.get(c.id, 0),
            "research_count": len(research_map.get(c.id, [])),
            "imported_competitor_count": imp_comp_counts.get(c.id, 0),
            "competitor_source": "demo and imported",
        }
        for c, in db.execute(select(City).order_by(City.name)).all()
    ]
    return envelope(rows, meta={"note": "Competitor counts combine seeded DEMO competitor records and user-imported competitors. research_count is the number of imported market-research records for the city."})


# ------------------------------------------------------------------------- city opportunity (default weights)

@router.get("/city-opportunity")
def city_opportunity(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    from app.services.scope import data_range
    filters = Filters(start_date=start_date, end_date=end_date)
    result = compute_scores(db, filters)
    return envelope(
        {
            "weights": result.weights,
            "total_weight": result.total_weight,
            "scored_cities": [r.model_dump() for r in result.scored_cities],
            "methodology": result.methodology,
            "note": result.note,
        },
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS", "provisional": True},
    )


# ------------------------------------------------------------------------- calculate scores (POST, adjustable weights)

@router.post("/calculate-scores")
def calculate_scores(
    weights: Optional[Dict[str, float]] = None,
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    from app.services.market_service import DEFAULT_WEIGHTS, FACTOR_LABELS
    from app.services.scope import data_range
    if weights is None:
        weights = {}
    canonical: Dict[str, float] = {}
    for k, v in weights.items():
        k = str(k).strip().lower()
        if k in DEFAULT_WEIGHTS:
            canonical[k] = float(v)
        else:
            matched = next((fk for fk, label in FACTOR_LABELS.items() if label.lower() == k or fk == k), None)
            if matched:
                canonical[matched] = float(v)
            else:
                raise ValueError(f"Unknown factor '{k}'.")
    filters = Filters(start_date=start_date, end_date=end_date)
    result = compute_scores(db, filters, canonical or None)
    return envelope(
        {
            "weights": result.weights,
            "total_weight": result.total_weight,
            "scored_cities": [r.model_dump() for r in result.scored_cities],
            "methodology": result.methodology,
            "note": result.note,
        },
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS", "provisional": True},
    )


# ------------------------------------------------------------------------- competitors

@router.get("/competitors")
def market_competitors(
    city_id: Optional[int] = Query(None, description="Filter to one city by city_id."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    city_names = _city_name_map(db)

    conditions = []
    if city_id is not None:
        city = db.get(City, city_id)
        if city is None:
            from app.api.deps import NotFoundError
            raise NotFoundError(f"Unknown city_id {city_id}.")
        conditions.append(City.id == city_id)

    demo_rows = db.execute(select(Competitor).order_by(Competitor.city_id, Competitor.name)).all()
    demo = [
        {
            "source": "DEMO ESTIMATE",
            "name": c.name,
            "city_id": c.city_id,
            "city": city_names.get(c.city_id, "Unknown"),
            "pricing_position": None,
            "customer_rating": float(c.estimated_rating) if c.estimated_rating is not None else None,
            "product_range": None,
            "delivery_coverage": None,
            "estimated_market_share": float(c.estimated_market_share) if c.estimated_market_share is not None else None,
            "estimated_customers": int(c.estimated_customers or 0),
            "estimated_revenue": float(c.estimated_revenue or 0),
            "delivery_fee": float(c.delivery_fee) if c.delivery_fee is not None else None,
            "estimated_delivery_time": int(c.estimated_delivery_time) if c.estimated_delivery_time is not None else None,
            "last_updated": None,
        }
        for c, in demo_rows
        if not conditions or c.city_id in {c2[0].id for c2 in db.execute(select(City).where(*conditions)).all()}
    ]
    imp_rows = db.execute(select(ImportedCompetitor).order_by(ImportedCompetitor.city_id, ImportedCompetitor.name)).all()
    imported = [
        {
            "source": ic.data_source,
            "name": ic.name,
            "city_id": ic.city_id,
            "city": city_names.get(ic.city_id, "Unknown"),
            "pricing_position": ic.pricing_position,
            "customer_rating": ic.customer_rating,
            "product_range": ic.product_range,
            "delivery_coverage": ic.delivery_coverage,
            "estimated_market_share": ic.estimated_market_share,
            "estimated_customers": None,
            "estimated_revenue": None,
            "delivery_fee": None,
            "estimated_delivery_time": None,
            "last_updated": ic.last_updated,
        }
        for ic, in imp_rows
        if not conditions or ic.city_id in {c2[0].id for c2 in db.execute(select(City).where(*conditions)).all()}
    ]

    return envelope(
        {
            "demo_competitors": demo,
            "imported_competitors": imported,
            "count": {"demo": len(demo), "imported": len(imported), "total": len(demo) + len(imported)},
        },
        meta={"note": "DEMO ESTIMATE records are synthetic seeded data, not verified competitor intelligence. USER_PROVIDED records come from user uploads."},
    )


# ------------------------------------------------------------------------- competitor analysis

@router.get("/competitor-analysis")
def competitor_analysis(
    city_id: Optional[int] = Query(None, description="Optional single-city focus."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    demo_by_city: Dict[int, List[Competitor]] = {}
    for c, in db.execute(select(Competitor).order_by(Competitor.city_id, Competitor.name)).all():
        demo_by_city.setdefault(c.city_id, []).append(c)
    imp_by_city: Dict[int, List[ImportedCompetitor]] = {}
    for c, in db.execute(select(ImportedCompetitor).order_by(ImportedCompetitor.city_id, ImportedCompetitor.name)).all():
        imp_by_city.setdefault(c.city_id, []).append(c)

    cities = [c for c, in db.execute(select(City).order_by(City.name)).all()]
    breakdown = []
    for c in cities:
        demo = demo_by_city.get(c.id, [])
        imp = imp_by_city.get(c.id, [])
        demo_prices = [d.delivery_fee for d in demo if d.delivery_fee is not None]
        breakdown.append({
            "city_id": c.id,
            "city": c.name,
            "demo_competitor_count": len(demo),
            "imported_competitor_count": len(imp),
            "total_competitor_records": len(demo) + len(imp),
            "demo_pricing_fees": sorted(set(demo_prices)),
            "imported_pricing_positions": [i.pricing_position for i in imp if i.pricing_position],
            "demo_avg_rating": round(sum(d.estimated_rating or 0 for d in demo) / max(len(demo), 1), 2) if demo else None,
            "demo_avg_delivery_time": round(sum(d.estimated_delivery_time or 0 for d in demo) / max(len(demo), 1), 1) if demo else None,
            "demo_max_market_share": max((d.estimated_market_share or 0) for d in demo) if demo else None,
        })

    return envelope(
        {"by_city": breakdown},
        meta={"data_source": "DEMO ESTIMATE + USER_PROVIDED", "note": "Pricing comparison uses delivery_fee (demo) and pricing_position (imported). Demo market shares are estimates, not verified."},
    )


# ------------------------------------------------------------------------- import

@router.post("/import")
def market_import(file: UploadFile = File(...), source_name: str = Form(default="USER_UPLOAD", description="Name to tag imported records with."), db: Session = Depends(get_db)):
    result = import_market_data(db, file, source_name)
    return envelope(
        result,
        meta={"note": f"Imported {result['imported']} records; {result['duplicates']} duplicates skipped; {result['skipped']} rows skipped."},
    )


# ------------------------------------------------------------------------- imported data

@router.get("/imported-data")
def imported_data(
    type_: Optional[str] = Query(None, description="Filter: 'market' or 'competitor'."),
    city_id: Optional[int] = Query(None, description="Filter by city_id."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    city_names = _city_name_map(db)

    market_rows = []
    comp_rows = []
    if type_ in ("market", None):
        q = select(MarketResearch)
        if city_id is not None:
            q = q.where(MarketResearch.city_id == city_id)
        market_rows = [r for r, in db.execute(q.order_by(MarketResearch.created_at.desc())).all()]
    if type_ in ("competitor", None):
        q = select(ImportedCompetitor)
        if city_id is not None:
            q = q.where(ImportedCompetitor.city_id == city_id)
        comp_rows = [r for r, in db.execute(q.order_by(ImportedCompetitor.created_at.desc())).all()]

    return envelope(
        {
            "market_research": [
                MarketResearchRow(
                    id=r.id,
                    city_id=r.city_id,
                    city=city_names.get(r.city_id),
                    estimated_market_size=r.estimated_market_size,
                    population=r.population,
                    target_customer_segment=r.target_customer_segment,
                    avg_competitor_pricing=r.avg_competitor_pricing,
                    competitor_count=r.competitor_count,
                    estimated_demand=r.estimated_demand,
                    source_name=r.source_name,
                    research_date=r.research_date,
                    measurement_unit=r.measurement_unit,
                    confidence_level=r.confidence_level,
                    created_at=r.created_at,
                ).model_dump()
                for r in market_rows
            ],
            "imported_competitors": [
                ImportedCompetitorRow(
                    id=r.id,
                    city_id=r.city_id,
                    city=city_names.get(r.city_id),
                    name=r.name,
                    pricing_position=r.pricing_position,
                    customer_rating=r.customer_rating,
                    product_range=r.product_range,
                    delivery_coverage=r.delivery_coverage,
                    estimated_market_share=r.estimated_market_share,
                    data_source=r.data_source,
                    last_updated=r.last_updated,
                    created_at=r.created_at,
                ).model_dump()
                for r in comp_rows
            ],
        },
        meta={"data_source": "USER_PROVIDED"},
    )


# ------------------------------------------------------------------------- expansion report

@router.get("/expansion-report/{city_id:int}")
def get_expansion_report(city_id: int, db: Session = Depends(get_db)) -> Dict[str, Any]:
    from app.services.filters import Filters
    filters = Filters()
    report = expansion_report(db, filters, city_id)
    return envelope(report, meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"})
