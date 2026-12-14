"""
Expense model.

Operating expenses by category and month. Feeds the financial analysis module
for gross profit, contribution margin, and break-even calculations.

Type hints only — the database layer uses plain sqlite3. These classes exist
for documentation, type hints, and the seed module.
"""

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class Expense(Base):
    __tablename__ = "expense"

    id = Column(Integer, primary_key=True, autoincrement=True)
    expense_id = Column(String, unique=True, nullable=False)
    category = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    expense_date = Column(DateTime, nullable=False)
    description = Column(String, nullable=True)
    is_fixed = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False)
