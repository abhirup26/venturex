"""
Health router placeholder.

The actual health endpoint is defined in main.py. This module exists so the
routes package has at least one router file to validate the structure.
"""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health-check")
async def health_check():
    return {"status": "ok"}
