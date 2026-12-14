"""
OrderItem model.

Each order can contain multiple line items. This model holds the product-level
detail needed for product performance and profitability analytics.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class OrderItem(Base):
    __tablename__ = "order_item"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, nullable=False)
    product_id = Column(String, nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    unit_cost = Column(Float, nullable=False)
    line_value = Column(Float, nullable=False)
    line_cost = Column(Float, nullable=False)
    created_at = Column(DateTime, nullable=False)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")
