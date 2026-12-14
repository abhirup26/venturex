"""
Payment model.

One payment record per completed order. Used for payment method analysis and
revenue reconciliation.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Payment(Base):
    __tablename__ = "payment"

    id = Column(Integer, primary_key=True, autoincrement=True)
    payment_id = Column(String, unique=True, nullable=False)
    order_id = Column(String, unique=True, nullable=False)
    amount = Column(Float, nullable=False)
    method = Column(String, nullable=False)
    status = Column(String, nullable=False, default="completed")
    created_at = Column(DateTime, nullable=False)

    order = relationship("Order", back_populates="payment")
