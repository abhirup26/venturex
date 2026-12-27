"""Recommendation feedback and outcome tracking.

Design rules
------------
1. Feedback records a user's opinion. It never trains, retrains or modifies a
   model. The only thing it can influence is a future ranking if the product
   chooses to do so, and that is not implemented here.
2. Outcomes record a measured business result, separately from opinion.
3. Every write is timestamped and attributed to a user where known.
4. Invalid input is rejected rather than coerced.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.sa_models import Recommendation, RecommendationFeedback, RecommendationOutcome

VALID_RATINGS = {1, 2, 3, 4, 5}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _recommendation_exists(db: Session, recommendation_id: str) -> bool:
    return (
        db.execute(select(Recommendation.id).where(Recommendation.id == recommendation_id))
        .scalar_one_or_none()
        is not None
    )


def add_feedback(
    db: Session,
    recommendation_id: str,
    *,
    rating: Optional[int] = None,
    useful: Optional[bool] = None,
    irrelevant: Optional[bool] = None,
    comment: Optional[str] = None,
    implemented: Optional[bool] = None,
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Record feedback for a recommendation.

    At least one signal must be provided. Rating, if given, must be 1..5.
    """
    if not _recommendation_exists(db, recommendation_id):
        raise ValueError("Recommendation not found.")

    if rating is not None and int(rating) not in VALID_RATINGS:
        raise ValueError(f"rating must be one of {sorted(VALID_RATINGS)}.")

    if all(v is None for v in (rating, useful, irrelevant, comment, implemented)):
        raise ValueError("Provide at least one feedback signal (rating, useful, irrelevant, comment, implemented).")

    if useful is not None and irrelevant is not None and useful and irrelevant:
        raise ValueError("useful and irrelevant cannot both be true.")

    now = _now()
    record = RecommendationFeedback(
        recommendation_id=recommendation_id,
        user_id=user_id,
        rating=int(rating) if rating is not None else None,
        useful=1 if useful else 0,
        irrelevant=1 if irrelevant else 0,
        comment=comment.strip() if comment and comment.strip() else None,
        implemented=1 if implemented else 0,
        created_at=now,
        updated_at=now,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _feedback_dict(record)


def _feedback_dict(record: RecommendationFeedback) -> Dict[str, Any]:
    return {
        "id": record.id,
        "recommendation_id": record.recommendation_id,
        "rating": record.rating,
        "useful": bool(record.useful),
        "irrelevant": bool(record.irrelevant),
        "comment": record.comment,
        "implemented": bool(record.implemented),
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "note": "Feedback is stored as given. It does not train or modify any model.",
    }


def add_outcome(
    db: Session,
    recommendation_id: str,
    *,
    metric_name: str,
    actual_value: Optional[float] = None,
    baseline_value: Optional[float] = None,
    unit: Optional[str] = None,
    note: Optional[str] = None,
    recorded_by: Optional[str] = None,
    measured_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Record a measured outcome for a recommendation."""
    if not _recommendation_exists(db, recommendation_id):
        raise ValueError("Recommendation not found.")
    if not metric_name or not metric_name.strip():
        raise ValueError("metric_name is required.")

    record = RecommendationOutcome(
        recommendation_id=recommendation_id,
        metric_name=metric_name.strip(),
        baseline_value=baseline_value,
        actual_value=actual_value,
        unit=unit,
        measured_at=measured_at or _now(),
        note=note.strip() if note and note.strip() else None,
        recorded_by=recorded_by,
        created_at=_now(),
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _outcome_dict(record)


def _outcome_dict(record: RecommendationOutcome) -> Dict[str, Any]:
    return {
        "id": record.id,
        "recommendation_id": record.recommendation_id,
        "metric_name": record.metric_name,
        "baseline_value": record.baseline_value,
        "actual_value": record.actual_value,
        "unit": record.unit,
        "measured_at": record.measured_at,
        "note": record.note,
        "recorded_by": record.recorded_by,
        "created_at": record.created_at,
    }


def list_feedback(db: Session, recommendation_id: str) -> List[Dict[str, Any]]:
    rows = db.execute(
        select(RecommendationFeedback)
        .where(RecommendationFeedback.recommendation_id == recommendation_id)
        .order_by(RecommendationFeedback.created_at.asc())
    ).scalars().all()
    return [_feedback_dict(row) for row in rows]


def list_outcomes(db: Session, recommendation_id: str) -> List[Dict[str, Any]]:
    rows = db.execute(
        select(RecommendationOutcome)
        .where(RecommendationOutcome.recommendation_id == recommendation_id)
        .order_by(RecommendationOutcome.measured_at.asc())
    ).scalars().all()
    return [_outcome_dict(row) for row in rows]


def feedback_summary(db: Session, recommendation_id: str) -> Dict[str, Any]:
    """Aggregate feedback counts for one recommendation."""
    rows = db.execute(
        select(
            func.count(RecommendationFeedback.id),
            func.coalesce(func.sum(RecommendationFeedback.useful), 0),
            func.coalesce(func.sum(RecommendationFeedback.irrelevant), 0),
            func.coalesce(func.sum(RecommendationFeedback.implemented), 0),
            func.avg(RecommendationFeedback.rating),
        ).where(RecommendationFeedback.recommendation_id == recommendation_id)
    ).one()
    total, useful, irrelevant, implemented, avg_rating = rows
    return {
        "recommendation_id": recommendation_id,
        "responses": int(total or 0),
        "useful": int(useful or 0),
        "irrelevant": int(irrelevant or 0),
        "implemented": int(implemented or 0),
        "average_rating": round(float(avg_rating), 2) if avg_rating is not None else None,
        "note": (
            "Counts are recorded feedback. They are not model training data and "
            "have not been used to change any model."
        ),
    }


def outcome_summary(db: Session, recommendation_id: str) -> Dict[str, Any]:
    """List outcomes and whether any baseline/actual pair exists."""
    rows = db.execute(
        select(RecommendationOutcome)
        .where(RecommendationOutcome.recommendation_id == recommendation_id)
        .order_by(RecommendationOutcome.measured_at.asc())
    ).scalars().all()
    return {
        "recommendation_id": recommendation_id,
        "outcomes": [_outcome_dict(row) for row in rows],
        "has_measurement": any(row.actual_value is not None for row in rows),
        "note": "Outcomes are measurements entered by a user. They are not forecasts.",
    }