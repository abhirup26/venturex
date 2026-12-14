"""
City model.

Each city has a population estimate, existing demand indicators, delivery cost
profile, and growth metrics. Used for market expansion scoring and revenue
breakdown by location.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class City(Base):
    __tablename__ = "city"

    id = Column(Integer, primary_key=True, autoincrement=True)
    city_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    state = Column(String, nullable=False)
    population_estimate = Column(Integer, nullable=False, default=0)
    existing_quickbite_customers = Column(Integer, nullable=False, default=0)
    existing_quickbite_orders = Column(Integer, nullable=False, default=0)
    average_order_value = Column(Float, nullable=True)
    order_growth_rate = Column(Float, nullable=True)
    estimated_delivery_cost_per_order = Column(Float, nullable=False, default=0.0)
    estimated_profitability = Column(Float, nullable=True)
    has_quickbite_center = Column(Boolean, nullable=False, default=False)
    notes = Column(String, nullable=True)
    created_at = Column(DateTime, nullable=False)

    customers = relationship("Customer", back_populates="city")
    competitor = relationship("Competitor", uselist=False, back_populates="city")
