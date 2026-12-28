"""Dataset registry, provenance and ownership helpers for Phase 1.

The registry is the single list of dataset keys accepted by ingestion and by
the API. Adding a dataset here also adds it to the category labels the
frontend uses.
"""

from __future__ import annotations

from typing import Dict, List

from app.datasets.catalogue import (
    CATEGORIES,
    DATASET_CATEGORY,
    DataCategory,
    DatasetProvenance,
    category_for_dataset,
    public_provenance,
)
from app.services.ingestion_service import DATASETS, SUPPORTED_FORMATS

# Categories that currently have at least one ingestible dataset. Listed in a
# stable order so menus do not jump around between requests.
CATEGORY_ORDER: List[str] = [
    "sales",
    "finance",
    "customers",
    "inventory",
    "marketing",
    "operations",
]


def category_datasets(category_key: str) -> List[str]:
    """Return the ingestion dataset keys that belong to a category."""
    return sorted(
        key for key, category in DATASET_CATEGORY.items() if category == category_key
    )


def categories_with_datasets() -> List[DataCategory]:
    """Return category descriptions, each with the datasets it holds."""
    return [
        DataCategory(
            key=key,
            label=CATEGORIES[key].label,
            description=CATEGORIES[key].description,
            datasets=category_datasets(key),
        )
        for key in CATEGORY_ORDER
        if key in CATEGORIES
    ]


def supported_formats() -> List[str]:
    """Return the file extensions ingestion accepts, for UI hints."""
    return sorted(SUPPORTED_FORMATS)


__all__ = [
    "CATEGORIES",
    "CATEGORY_ORDER",
    "DATASET_CATEGORY",
    "DataCategory",
    "DatasetProvenance",
    "category_datasets",
    "category_for_dataset",
    "categories_with_datasets",
    "public_provenance",
    "supported_formats",
]