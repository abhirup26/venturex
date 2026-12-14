"""
Product model.

Each product belongs to a category and carries a selling price and cost price
so profitability can be computed by the analytics layer.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Product(Base):
    __tablename__ = "product"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    subcategory = Column(String, nullable=True)
    price = Column(Float, nullable=False)
    cost = Column(Float, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(String, nullable=False)

    @property
    def margin(self) -> float:
        return self.price - self.cost

    @property
    def margin_pct(self) -> float:
        return (self.margin / self.price * 100) if self.price else 0.0
