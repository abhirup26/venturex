"""
Order model.

Central transaction record. Links a customer, a city, an optional discount,
and carries the order value, status, and timestamps.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, unique=True, nullable=False)
    customer_id = Column(String, nullable=False)
    city_id = Column(Integer, nullable=False)
    discount_id = Column(Integer, nullable=True)
    order_date = Column(DateTime, nullable=False)
    order_value = Column(Float, nullable=False)
    status = Column(String, nullable=False, default="completed")
    is_return = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False)

    customer = relationship("Customer", back_populates="orders", foreign_keys=[customer_id])
    city = relationship("City", foreign_keys=[city_id])
    discount = relationship("Discount", foreign_keys=[discount_id])
    items = relationship("OrderItem", back_populates="order")
    payment = relationship("Payment", uselist=False, back_populates="order")
    delivery = relationship("Delivery", uselist=False, back_populates="order")
