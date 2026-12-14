"""
Delivery model.

Records delivery cost and time per order. Used for city-level delivery cost
analysis and delivery efficiency metrics.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Delivery(Base):
    __tablename__ = "delivery"

    id = Column(Integer, primary_key=True, autoincrement=True)
    delivery_id = Column(String, unique=True, nullable=False)
    order_id = Column(String, unique=True, nullable=False)
    delivery_fee = Column(Float, nullable=False)
    delivery_cost = Column(Float, nullable=False)
    delivery_time_minutes = Column(Integer, nullable=False)
    delivery_status = Column(String, nullable=False, default="delivered")
    created_at = Column(DateTime, nullable=False)

    order = relationship("Order", back_populates="delivery")
