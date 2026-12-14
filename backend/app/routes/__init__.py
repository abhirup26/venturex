"""
Route modules for VentureX API.

Each file below defines a FastAPI router for one analytics module.
Modules marked legacy are Part 2 placeholders and are not part of Part 3.
"""

from app.routes import (  # noqa: F401
    cities,
    customers,
    data,
    expansion,
    financial,
    marketing,
    overview,
    products,
    recommendations,
    reports,
    revenue,
)
