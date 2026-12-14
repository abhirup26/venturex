"""
Discount model.

Tracks discount campaigns and individual usages so the marketing module can
compute campaign ROI, discount-driven revenue, and profitability impact.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Boolean
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Discount(Base):
    __tablename__ = "discount"

    id = Column(Integer, primary_key=True, autoincrement=True)
    discount_id = Column(String, unique=True, nullable=False)
    campaign_name = Column(String, nullable=False)
    discount_type = Column(String, nullable=False, default="percent")
    value = Column(Float, nullable=False)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=True)
    usage_limit = Column(Integer, nullable=True)
    used_count = Column(Integer, nullable=False, default=0)
    total_discount_given = Column(Float, nullable=False, default=0.0)
    total_revenue_with_discount = Column(Float, nullable=False, default=0.0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False)

    usages = relationship("DiscountUsage", back_populates="discount")


class DiscountUsage(Base):
    __tablename__ = "discount_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, unique=True, nullable=False)
    discount_id = Column(String, nullable=False)
    discount_applied = Column(Float, nullable=False)
    order_value_before = Column(Float, nullable=False)
    order_value_after = Column(Float, nullable=False)
    created_at = Column(DateTime, nullable=False)

    discount = relationship("Discount", back_populates="usages")
