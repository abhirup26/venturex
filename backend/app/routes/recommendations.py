"""
Business Recommendation Engine API (Part 10).

Endpoints for generating, viewing, managing and analyzing recommendations.
"""

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, get_filters
from app.database.sa_models import Recommendation
from app.schemas.recommendations import (
    ImpactAnalysisRow,
    PaginatedRecommendations,
    PriorityAnalysisRow,
    RecommendationDetail,
    RecommendationNoteRow,
    RecommendationRow,
    RecommendationsData,
    RecommendationsSummary,
    StatusUpdateRequest,
    AssignRequest,
    NoteRequest,
    InsightRow,
)
from app.services.filters import Filters
from app.services.recommendation_service import (
    add_note,
    assign_recommendation,
    generate_recommendations,
    get_insights,
    get_impact_analysis,
    get_priority_analysis,
    get_recommendation,
    get_summary,
    update_recommendation_status,
)

router = APIRouter(prefix="/recommendations", tags=["business recommendations"])


@router.get("", response_model=Dict[str, Any])
def list_recommendations(
    category: Optional[str] = Query(None, description="Filter by category."),
    priority: Optional[str] = Query(None, description="Filter by priority."),
    city: Optional[str] = Query(None, description="Filter by city or segment."),
    status: Optional[str] = Query(None, description="Filter by status."),
    search: Optional[str] = Query(None, description="Search in title and description."),
    page: int = Query(1, ge=1, description="Page number."),
    limit: int = Query(20, ge=1, le=100, description="Items per page."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """List recommendations with optional filters and pagination."""
    query = select(Recommendation)

    if category:
        query = query.where(Recommendation.category.ilike(f"%{category}%"))
    if priority:
        query = query.where(Recommendation.priority == priority)
    if city:
        query = query.where(Recommendation.city_or_segment.ilike(f"%{city}%"))
    if status:
        query = query.where(Recommendation.status == status)
    if search:
        query = query.where(
            Recommendation.title.ilike(f"%{search}%")
            | Recommendation.description.ilike(f"%{search}%")
        )

    total = db.execute(query).scalars().all()
    total_count = len(total)

    query = query.order_by(
        Recommendation.priority.desc(),
        Recommendation.overall_score.desc(),
    )
    query = query.offset((page - 1) * limit).limit(limit)

    recs = db.execute(query).scalars().all()

    return envelope(
        PaginatedRecommendations(
            recommendations=[
                RecommendationRow(
                    id=r.id,
                    title=r.title,
                    category=r.category,
                    description=r.description,
                    priority=r.priority,
                    confidence=r.confidence,
                    status=r.status,
                    owner=r.owner,
                    target_completion_date=r.target_completion_date,
                    overall_score=r.overall_score,
                    data_completeness_score=r.confidence_score,
                    created_at=r.created_at,
                )
                for r in recs
            ],
            pagination={
                "page": page,
                "limit": limit,
                "total": total_count,
                "pages": (total_count + limit - 1) // limit if limit else 0,
            },
        ),
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )


@router.get("/summary", response_model=Dict[str, Any])
def get_recommendations_summary(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get recommendation summary KPIs."""
    filters = get_filters(start_date, end_date, None, None, "completed", None, db)
    summary = get_summary(db, filters)

    return envelope(
        summary,
        meta={
            "data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS",
            "note": "Potential revenue improvement and cost reduction are scenario estimates based on explicit assumptions, not guaranteed results.",
        },
    )


@router.get("/insights", response_model=Dict[str, Any])
def get_recommendations_insights(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get insights from the recommendation engine."""
    filters = get_filters(start_date, end_date, None, None, "completed", None, db)
    insights = get_insights(db, filters)

    return envelope(
        {"insights": insights},
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )


@router.get("/priority-analysis", response_model=Dict[str, Any])
def get_priority_analysis_endpoint(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get priority analysis for all recommendations."""
    filters = get_filters(start_date, end_date, None, None, "completed", None, db)
    analysis = get_priority_analysis(db, filters)

    return envelope(
        {"priority_analysis": analysis},
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )


@router.get("/impact-analysis", response_model=Dict[str, Any])
def get_impact_analysis_endpoint(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get impact analysis for all recommendations."""
    filters = get_filters(start_date, end_date, None, None, "completed", None, db)
    analysis = get_impact_analysis(db, filters)

    return envelope(
        {"impact_analysis": analysis},
        meta={
            "data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS",
            "note": "Estimated revenue and cost impacts are scenario estimates based on explicit assumptions, not guaranteed results.",
        },
    )


@router.get("/{recommendation_id}", response_model=Dict[str, Any])
def get_recommendation_endpoint(
    recommendation_id: str,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get a single recommendation with full details."""
    detail = get_recommendation(db, recommendation_id)

    return envelope(
        detail,
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )


@router.post("/generate", response_model=Dict[str, Any])
def generate_recommendations_endpoint(
    start_date: Optional[str] = Query(None, description="Inclusive start date (YYYY-MM-DD)."),
    end_date: Optional[str] = Query(None, description="Inclusive end date (YYYY-MM-DD)."),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Generate recommendations from current data."""
    filters = get_filters(start_date, end_date, None, None, "completed", None, db)
    data = generate_recommendations(db, filters)

    return envelope(
        data,
        meta={
            "data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS",
            "note": "Recommendations are generated from actual database metrics using rule-based analysis.",
        },
    )


@router.patch("/{recommendation_id}/status", response_model=Dict[str, Any])
def update_status_endpoint(
    recommendation_id: str,
    request: StatusUpdateRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Update recommendation status."""
    updated = update_recommendation_status(db, recommendation_id, request.status)

    return envelope(
        {"recommendation": updated},
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )


@router.patch("/{recommendation_id}/assign", response_model=Dict[str, Any])
def assign_recommendation_endpoint(
    recommendation_id: str,
    request: AssignRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Assign a recommendation to an owner."""
    updated = assign_recommendation(db, recommendation_id, request.owner, request.target_date)

    return envelope(
        {"recommendation": updated},
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )


@router.post("/{recommendation_id}/notes", response_model=Dict[str, Any])
def add_note_endpoint(
    recommendation_id: str,
    request: NoteRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Add a note to a recommendation."""
    note = add_note(db, recommendation_id, request.author, request.note)

    return envelope(
        {"note": note},
        meta={"data_source": "SYNTHETIC DEMO DATA + COMPUTED INDICATORS"},
    )
