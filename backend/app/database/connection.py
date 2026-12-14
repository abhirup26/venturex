"""
Database connection façade.

This module is the public entry point for the data layer. Routes and services
should import from here rather than reaching into app.database directly.
"""

from app.database import (
    DB_PATH,
    DB_DIR,
    get_connection,
    seed_data_if_empty,
    model_classes,
)

__all__ = [
    "DB_PATH",
    "DB_DIR",
    "get_connection",
    "seed_data_if_empty",
    "model_classes",
]
