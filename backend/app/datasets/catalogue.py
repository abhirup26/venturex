"""Business data categories and public dataset provenance.

Nothing here mixes public reference data with a customer's own data. Every
record carries an owner and a source, and queries are scoped by both. A public
dataset may only be pulled in when the caller asks for it explicitly and the
licence record agrees.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class DataCategory:
    key: str
    label: str
    description: str
    # Dataset keys that belong to this category. Filled in by the catalogue
    # below (kept as a plain mapping so the list stays data, not logic).
    datasets: List[str] = field(default_factory=list)


CATEGORIES: Dict[str, DataCategory] = {
    "sales": DataCategory(
        "sales",
        "Sales",
        "Orders, order lines and payment records.",
    ),
    "finance": DataCategory(
        "finance",
        "Finance",
        "Expenses and financial records.",
    ),
    "customers": DataCategory(
        "customers",
        "Customers",
        "Customer and city master data.",
    ),
    "inventory": DataCategory(
        "inventory",
        "Inventory",
        "Product catalogue records used for stock and margin analysis.",
    ),
    "marketing": DataCategory(
        "marketing",
        "Marketing",
        "Campaign and discount records.",
    ),
    "operations": DataCategory(
        "operations",
        "Operations",
        "Competitor, delivery and operational records.",
    ),
}

# Maps each ingestion dataset key to one business category.
DATASET_CATEGORY: Dict[str, str] = {
    "orders": "sales",
    "order_items": "sales",
    "payments": "sales",
    "expenses": "finance",
    "customers": "customers",
    "cities": "customers",
    "products": "inventory",
    "competitors": "operations",
}


def category_for_dataset(dataset_key: str) -> Optional[str]:
    """Return the business category key for an ingestion dataset key."""
    return DATASET_CATEGORY.get(dataset_key)


@dataclass(frozen=True)
class DatasetProvenance:
    """Who supplied a dataset and under what licence.

    ``owner_type`` is either ``"customer"`` (a private customer dataset that
    belongs to one organisation) or ``"public"`` (a dataset anyone may use
    only under the licence recorded here). Public data never lands in a
    customer's tenant unless an explicit copy-and-attribution step runs.
    """

    source_name: str
    source_url: str = ""
    licence: str = ""
    licence_url: str = ""
    owner_type: str = "customer"  # customer | public
    owner_org_id: Optional[int] = None
    version: str = "1"
    imported_at: str = ""
    notes: str = ""


def public_provenance(
    source_name: str,
    licence: str,
    *,
    source_url: str = "",
    licence_url: str = "",
    version: str = "1",
    notes: str = "",
) -> DatasetProvenance:
    """Build a provenance record for a public, properly licensed dataset."""
    if not licence.strip():
        raise ValueError("A public dataset needs a licence before it can be imported.")
    return DatasetProvenance(
        source_name=source_name,
        source_url=source_url,
        licence=licence.strip(),
        licence_url=licence_url,
        owner_type="public",
        version=version,
        notes=notes,
    )


__all__ = [
    "CATEGORIES",
    "DATASET_CATEGORY",
    "DatasetProvenance",
    "category_for_dataset",
    "public_provenance",
]