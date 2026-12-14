"""
Competitor model.

Contains estimated competitor presence per city — used in the market
expansion scoring model. All values are DEMO estimates.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Competitor(Base):
    __tablename__ = "competitor"

    id = Column(Integer, primary_key=True, autoincrement=True)
    competitor_id = Column(String, unique=True, nullable=False)
    city_id = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    estimated_market_share = Column(Float, nullable=False)
    estimated_customers = Column(Integer, nullable=False)
    estimated_revenue = Column(Float, nullable=False)
    delivery_fee = Column(Float, nullable=True)
    estimated_rating = Column(Float, nullable=True)
    estimated_delivery_time = Column(Integer, nullable=True)
    source = Column(String, nullable=False, default="DEMO ESTIMATE")
    created_at = Column(DateTime, nullable=False)

    city = relationship("City")
