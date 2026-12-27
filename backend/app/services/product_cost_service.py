"""Product cost management CRUD."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.database.sa_models import Product, ProductCost


def _total(cost: ProductCost) -> float:
    return (
        cost.purchase_cost
        + cost.manufacturing_cost
        + cost.shipping_cost
        + cost.tax_cost
        + cost.other_cost
    )


def _serialize(row: ProductCost) -> Dict[str, Any]:
    return {
        "id": row.id,
        "product_id": row.product_id,
        "purchase_cost": row.purchase_cost,
        "manufacturing_cost": row.manufacturing_cost,
        "shipping_cost": row.shipping_cost,
        "tax_cost": row.tax_cost,
        "other_cost": row.other_cost,
        "total_cost": round(_total(row), 2),
        "effective_from": row.effective_from,
        "created_at": row.created_at,
    }


def list_costs(db: Session, product_id: Optional[str] = None) -> List[Dict[str, Any]]:
    stmt = select(ProductCost)
    if product_id:
        stmt = stmt.where(ProductCost.product_id == product_id)
    rows = db.execute(stmt).scalars().all()
    return [_serialize(row) for row in rows]


def create_cost(db: Session, payload: Dict[str, Any]) -> Dict[str, Any]:
    product = db.execute(
        select(Product).where(Product.product_id == payload["product_id"])
    ).scalar_one_or_none()
    if product is None:
        raise NotFoundError(
            f"Product '{payload['product_id']}' was not found.",
            details={"product_id": payload["product_id"]},
        )
    row = ProductCost(
        product_id=payload["product_id"],
        purchase_cost=float(payload.get("purchase_cost", 0.0)),
        manufacturing_cost=float(payload.get("manufacturing_cost", 0.0)),
        shipping_cost=float(payload.get("shipping_cost", 0.0)),
        tax_cost=float(payload.get("tax_cost", 0.0)),
        other_cost=float(payload.get("other_cost", 0.0)),
        effective_from=payload.get("effective_from")
        or datetime.now(timezone.utc).date().isoformat(),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize(row)


def update_cost(db: Session, cost_id: int, payload: Dict[str, Any]) -> Dict[str, Any]:
    row = db.execute(select(ProductCost).where(ProductCost.id == cost_id)).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Product cost entry {cost_id} was not found.")
    for field in ["purchase_cost", "manufacturing_cost", "shipping_cost", "tax_cost", "other_cost", "effective_from"]:
        if field in payload and payload[field] is not None:
            setattr(row, field, payload[field])
    db.commit()
    db.refresh(row)
    return _serialize(row)


def delete_cost(db: Session, cost_id: int) -> None:
    row = db.execute(select(ProductCost).where(ProductCost.id == cost_id)).scalar_one_or_none()
    if row is None:
        raise NotFoundError(f"Product cost entry {cost_id} was not found.")
    db.delete(row)
    db.commit()
