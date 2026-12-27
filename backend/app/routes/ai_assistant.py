"""AI assistant and anomaly detection endpoints."""

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.services import ai_assistant_service as ai

router = APIRouter(prefix="/ai", tags=["ai"])


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500)


@router.post("/ask")
def ask(payload: AskRequest, db: Session = Depends(get_db), _user=Depends(require_permission("ai.use"))):
    result = ai.answer_question(db, payload.question)
    return envelope(result)


@router.get("/anomalies")
def anomalies(db: Session = Depends(get_db), _user=Depends(require_permission("ai.use"))):
    result = ai.detect_anomalies(db)
    return envelope(result)