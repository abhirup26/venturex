"""
Customer model.

Stores customer profile, location, signup date, and segmentation metadata.
Segment is recomputed by the RFM service and stored for fast lookup.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customer"

    id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    email = Column(String, nullable=False)
    city_id = Column(Integer, nullable=False)
    signup_date = Column(DateTime, nullable=False)
    segment = Column(String, nullable=True)
    rfm_recency = Column(Integer, nullable=True)
    rfm_frequency = Column(Integer, nullable=True)
    rfm_monetary = Column(Float, nullable=True)
    lifetime_value = Column(Float, nullable=True)
    churn_risk = Column(String, nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False)
