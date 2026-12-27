"""Recommendation feedback and outcome tracking endpoints.

Feedback records user opinion; outcomes record measured results. Neither
endpoint trains or modifies a model.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from sqlalchemy import select
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db
from app.database.sa_models import Recommendation
from app.services import feedback_service
from app.services.feedback_service import (
    add_feedback,
    add_outcome,
    feedback_summary,
    list_feedback,
    list_outcomes,
    outcome_summary,
)

router = APIRouter(prefix="/recommendations", tags=["feedback"])


class FeedbackRequest(BaseModel):
    rating: Optional[int] = Field(None, ge=1, le=5)
    useful: Optional[bool] = None
    irrelevant: Optional[bool] = None
    comment: Optional[str] = Field(None, max_length=2000)
    implemented: Optional[bool] = None


class OutcomeRequest(BaseModel):
    metric_name: str = Field(..., min_length=1, max_length=120)
    actual_value: Optional[float] = None
    baseline_value: Optional[float] = None
    unit: Optional[str] = Field(None, max_length=40)
    note: Optional[str] = Field(None, max_length=2000)
    recorded_by: Optional[str] = Field(None, max_length=120)
    measured_at: Optional[str] = None


def _get_recommendation_or_404(db: Session, recommendation_id: str) -> None:
    exists = (
        db.execute(select(Recommendation.id).where(Recommendation.id == recommendation_id))
        .scalar_one_or_none()
        is not None
    )
    if not exists:
        raise HTTPException(status_code=404, detail="Recommendation not found.")


@router.post("/{recommendation_id}/feedback")
def post_feedback(
    recommendation_id: str,
    payload: FeedbackRequest,
    db: Session = Depends(get_db),
):
    """Record user feedback for a recommendation.

    Feedback never trains or modifies a model. It stores opinion and
    implementation flags only.
    """
    _get_recommendation_or_404(db, recommendation_id)
    try:
        record = add_feedback(
            db,
            recommendation_id,
            rating=payload.rating,
            useful=payload.useful,
            irrelevant=payload.irrelevant,
            comment=payload.comment,
            implemented=payload.implemented,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return envelope({"feedback": record, "summary": feedback_summary(db, recommendation_id)})


@router.get("/{recommendation_id}/feedback")
def get_feedback(
    recommendation_id: str,
    db: Session = Depends(get_db),
):
    """List feedback for a recommendation."""
    _get_recommendation_or_404(db, recommendation_id)
    return envelope(
        {
            "recommendation_id": recommendation_id,
            "feedback": list_feedback(db, recommendation_id),
            "summary": feedback_summary(db, recommendation_id),
        }
    )


@router.post("/{recommendation_id}/outcome")
def post_outcome(
    recommendation_id: str,
    payload: OutcomeRequest,
    db: Session = Depends(get_db),
):
    """Record a measured outcome for a recommendation."""
    _get_recommendation_or_404(db, recommendation_id)
    try:
        record = add_outcome(
            db,
            recommendation_id,
            metric_name=payload.metric_name,
            actual_value=payload.actual_value,
            baseline_value=payload.baseline_value,
            unit=payload.unit,
            note=payload.note,
            recorded_by=payload.recorded_by,
            measured_at=payload.measured_at,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return envelope({"outcome": record, "summary": outcome_summary(db, recommendation_id)})


@router.get("/{recommendation_id}/outcome")
def get_outcome(
    recommendation_id: str,
    db: Session = Depends(get_db),
):
    """List recorded outcomes for a recommendation."""
    _get_recommendation_or_404(db, recommendation_id)
    return envelope(outcome_summary(db, recommendation_id))


@router.get("/{recommendation_id}/tracking")
def get_tracking(
    recommendation_id: str,
    db: Session = Depends(get_db),
):
    """Combined feedback and outcome view for one recommendation."""
    _get_recommendation_or_404(db, recommendation_id)
    return envelope(
        {
            "recommendation_id": recommendation_id,
            "feedback": list_feedback(db, recommendation_id),
            "feedback_summary": feedback_summary(db, recommendation_id),
            "outcomes": list_outcomes(db, recommendation_id),
            "outcome_summary": outcome_summary(db, recommendation_id),
            "note": (
                "Feedback is opinion; outcomes are measurements. Neither changes a model."
            ),
        }
    )