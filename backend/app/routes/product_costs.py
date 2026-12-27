"""Product cost management endpoints."""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.api.deps import envelope, get_db, require_permission
from app.core.errors import InvalidParameterError
from app.services import audit_service
from app.services import product_cost_service as pcs

router = APIRouter(prefix="/product-costs", tags=["product-costs"])


def _validate_effective_from(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    text_value = value.strip()
    if not text_value:
        return None
    try:
        date.fromisoformat(text_value)
    except ValueError as exc:
        raise ValueError("effective_from must use ISO date format YYYY-MM-DD.") from exc
    return text_value


class ProductCostRequest(BaseModel):
    product_id: str = Field(..., min_length=1, max_length=64)
    purchase_cost: float = Field(0, ge=0)
    manufacturing_cost: float = Field(0, ge=0)
    shipping_cost: float = Field(0, ge=0)
    tax_cost: float = Field(0, ge=0)
    other_cost: float = Field(0, ge=0)
    effective_from: Optional[str] = None

    @field_validator("product_id")
    @classmethod
    def _strip_product_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("product_id must not be blank.")
        return cleaned

    @field_validator("effective_from")
    @classmethod
    def _check_date(cls, value: Optional[str]) -> Optional[str]:
        return _validate_effective_from(value)


class ProductCostUpdate(BaseModel):
    purchase_cost: Optional[float] = Field(None, ge=0)
    manufacturing_cost: Optional[float] = Field(None, ge=0)
    shipping_cost: Optional[float] = Field(None, ge=0)
    tax_cost: Optional[float] = Field(None, ge=0)
    other_cost: Optional[float] = Field(None, ge=0)
    effective_from: Optional[str] = None

    @field_validator("effective_from")
    @classmethod
    def _check_date(cls, value: Optional[str]) -> Optional[str]:
        return _validate_effective_from(value)


@router.get("")
def list_product_costs(product_id: Optional[str] = Query(None), db: Session = Depends(get_db), _user=Depends(require_permission("product_costs.read"))):
    return envelope({"items": pcs.list_costs(db, product_id)})


@router.post("")
def create_product_cost(payload: ProductCostRequest, db: Session = Depends(get_db), _user=Depends(require_permission("product_costs.write"))):
    item = pcs.create_cost(db, payload.model_dump())
    audit_service.log_action(db, "create_product_cost", _user.id, "product_cost", str(item["id"]))
    return envelope(item)


@router.put("/{cost_id}")
def update_product_cost(cost_id: int, payload: ProductCostUpdate, db: Session = Depends(get_db), _user=Depends(require_permission("product_costs.write"))):
    item = pcs.update_cost(db, cost_id, payload.model_dump(exclude_none=True))
    audit_service.log_action(db, "update_product_cost", _user.id, "product_cost", str(cost_id))
    return envelope(item)


@router.delete("/{cost_id}")
def delete_product_cost(cost_id: int, db: Session = Depends(get_db), _user=Depends(require_permission("product_costs.delete"))):
    pcs.delete_cost(db, cost_id)
    audit_service.log_action(db, "delete_product_cost", _user.id, "product_cost", str(cost_id))
    return envelope({"deleted": True})
