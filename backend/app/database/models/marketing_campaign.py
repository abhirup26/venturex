"""
Marketing campaign model.

Track marketing campaigns separate from product-level discounts so the
marketing module can compute campaign-level ROI, acquisition, and repeat
purchase behaviour.

Type hints only — the database layer uses plain sqlite3.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class MarketingCampaign(Base):
    __tablename__ = "marketing_campaign"

    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(String, unique=True, nullable=False)
    name = Column(String, nullable=False)
    channel = Column(String, nullable=False)
    city_id = Column(Integer, nullable=True)
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=True)
    budget_inr = Column(Float, nullable=False, default=0.0)
    spend_inr = Column(Float, nullable=False, default=0.0)
    impressions = Column(Integer, nullable=False, default=0)
    clicks = Column(Integer, nullable=False, default=0)
    conversions = Column(Integer, nullable=False, default=0)
    acquired_customers = Column(Integer, nullable=False, default=0)
    total_revenue_attributed = Column(Float, nullable=False, default=0.0)
    total_discount_cost = Column(Float, nullable=False, default=0.0)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False)

    city = relationship("City")

    @property
    def roi_pct(self) -> Optional[float]:
        if self.spend_inr <= 0:
            return None
        return (self.total_revenue_attributed - self.spend_inr) / self.spend_inr * 100

    @property
    def cac(self) -> Optional[float]:
        if self.acquired_customers <= 0:
            return None
        return self.spend_inr / self.acquired_customers


class CampaignUsage(Base):
    __tablename__ = "campaign_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, unique=True, nullable=False)
    campaign_id = Column(String, nullable=False)
    conversion_value = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime, nullable=False)
