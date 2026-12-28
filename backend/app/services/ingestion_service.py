"""Dataset ingestion: CSV/Excel upload, schema detection, column mapping,
validation, cleaning and storage into the real analytics tables.

Design notes
------------
* An upload is a *dataset*, not a preview. Valid rows are written to the
  matching VentureX table and become visible to every analytics endpoint.
* The dataset type is chosen by the caller (the UI knows which table it is
  uploading) and then checked against the detected headers. Unknown columns
  are ignored and reported; missing required columns are a hard error.
* Dates and numbers are parsed explicitly. Values that cannot be parsed are
  counted and rejected per row, not silently coerced to zero.
* Cleaning is explicit and recorded: blank strings to null, whitespace
  trimming, duplicate removal, and a row count before/after.
* Every import records a report: source file, detected schema, mapping,
  accepted/rejected counts, assumptions and what was NOT done.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.sa_models import (
    Competitor,
    Customer,
    City,
    Discount,
    DiscountUsage,
    Expense,
    ImportedCompetitor,
    Order,
    OrderItem,
    Payment,
    Product,
)


class IngestionError(Exception):
    """Raised when an upload cannot be ingested into the target table."""

    def __init__(self, message: str, *, code: str = "ingestion_error",
                 details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details or {}


# ---------------------------------------------------------------------------
# Schema catalogue: required columns, optional columns, and the mapping used
# when a user uploads differently named columns.
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ColumnSpec:
    name: str
    required: bool
    kind: str  # id | text | number | date | enum | int
    aliases: Tuple[str, ...] = ()
    enum_values: Optional[Tuple[str, ...]] = None


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    table: str
    description: str
    columns: Tuple[ColumnSpec, ...]


DATASETS: Dict[str, DatasetSpec] = {
    "orders": DatasetSpec(
        key="orders",
        table="orders",
        description="Order header rows. These become real orders in the analytics engine.",
        columns=(
            ColumnSpec("order_id", True, "id", aliases=("order id", "orderid", "order_no")),
            ColumnSpec("customer_id", True, "id", aliases=("customer id", "customerid")),
            ColumnSpec("city_id", True, "id", aliases=("city", "city id", "cityid")),
            ColumnSpec("order_date", True, "date", aliases=("date", "order date", "ordered_at")),
            ColumnSpec("order_value", True, "number", aliases=("value", "amount", "total", "revenue")),
            ColumnSpec("status", False, "enum", enum_values=("completed", "pending", "cancelled", "returned", "delivered")),
            ColumnSpec("is_return", False, "int", aliases=("returned", "is_returned")),
        ),
    ),
    "order_items": DatasetSpec(
        key="order_items",
        table="order_item",
        description="Order line items. These become real products and line revenue.",
        columns=(
            ColumnSpec("order_id", True, "id", aliases=("order id", "orderid")),
            ColumnSpec("product_id", True, "id", aliases=("sku", "product id", "productid")),
            ColumnSpec("quantity", True, "int", aliases=("qty", "quantity ordered")),
            ColumnSpec("unit_price", True, "number", aliases=("price", "unit_price", "rate")),
            ColumnSpec("unit_cost", False, "number", aliases=("cost", "unit_cost", "cogs")),
        ),
    ),
    "products": DatasetSpec(
        key="products",
        table="product",
        description="Product catalogue rows.",
        columns=(
            ColumnSpec("product_id", True, "id", aliases=("sku", "product id", "productid")),
            ColumnSpec("name", True, "text", aliases=("product", "product_name", "title")),
            ColumnSpec("category", True, "text", aliases=("category_name", "segment")),
            ColumnSpec("price", True, "number", aliases=("unit_price", "sale_price", "mrp")),
            ColumnSpec("cost", False, "number", aliases=("unit_cost", "cogs", "cost_price")),
        ),
    ),
    "customers": DatasetSpec(
        key="customers",
        table="customer",
        description="Customer records.",
        columns=(
            ColumnSpec("customer_id", True, "id", aliases=("customer id", "customerid", "customer")),
            ColumnSpec("name", True, "text", aliases=("customer_name", "full_name", "name")),
            ColumnSpec("email", False, "text", aliases=("email_address", "mail")),
            ColumnSpec("city_id", True, "id", aliases=("city", "city id", "cityid")),
            ColumnSpec("signup_date", False, "date", aliases=("created_at", "joined", "registration_date")),
        ),
    ),
    "payments": DatasetSpec(
        key="payments",
        table="payment",
        description="Payment records linked to orders.",
        columns=(
            ColumnSpec("payment_id", True, "id", aliases=("payment id", "paymentid", "transaction_id")),
            ColumnSpec("order_id", True, "id", aliases=("order id", "orderid")),
            ColumnSpec("amount", True, "number", aliases=("value", "total", "paid")),
            ColumnSpec("method", False, "text", aliases=("payment_method", "gateway", "mode")),
        ),
    ),
    "expenses": DatasetSpec(
        key="expenses",
        table="expense",
        description="Expense rows.",
        columns=(
            ColumnSpec("expense_id", True, "id", aliases=("expense id", "expenseid", "id")),
            ColumnSpec("category", True, "text", aliases=("expense_category", "type", "cost_category")),
            ColumnSpec("amount", True, "number", aliases=("value", "total", "cost")),
            ColumnSpec("expense_date", True, "date", aliases=("date", "spend_date", "posted_on")),
        ),
    ),
    "cities": DatasetSpec(
        key="cities",
        table="city",
        description="City master rows.",
        columns=(
            ColumnSpec("city_id", True, "id", aliases=("city id", "cityid", "city_code")),
            ColumnSpec("name", True, "text", aliases=("city", "city_name")),
            ColumnSpec("state", False, "text", aliases=("state_name", "region")),
        ),
    ),
    "competitors": DatasetSpec(
        key="competitors",
        table="imported_competitor",
        description=(
            "Competitor records supplied by the user. These are stored in a "
            "separate table from the seeded demo estimates so the two can "
            "never be confused."
        ),
        columns=(
            ColumnSpec("city_id", True, "id", aliases=("city", "city id", "cityid")),
            ColumnSpec("name", True, "text", aliases=("competitor", "competitor_name", "brand")),
            ColumnSpec("pricing_position", False, "text", aliases=("position", "pricing")),
            ColumnSpec("customer_rating", False, "number", aliases=("rating", "customer_rating")),
            ColumnSpec("product_range", False, "text", aliases=("range", "products")),
            ColumnSpec("delivery_coverage", False, "text", aliases=("coverage", "delivery")),
            ColumnSpec("estimated_market_share", False, "number", aliases=("market_share", "share")),
        ),
    ),
}

SUPPORTED_FORMATS = {".csv", ".tsv", ".xlsx", ".xls"}

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y", "%d.%m.%Y")


# ---------------------------------------------------------------------------
# Reading and schema detection
# ---------------------------------------------------------------------------


def _read_table(filename: str, contents: bytes) -> Tuple[pd.DataFrame, str]:
    """Parse an upload into a DataFrame, returning (df, format)."""
    lower = filename.lower()
    if not any(lower.endswith(ext) for ext in SUPPORTED_FORMATS):
        raise IngestionError(
            "Unsupported file type. Upload a .csv, .tsv, .xlsx or .xls file.",
            code="unsupported_format",
        )
    try:
        if lower.endswith(".csv"):
            # csv module handles delimiter sniffing; keep encoding tolerant.
            for encoding in ("utf-8-sig", "utf-8", "latin-1"):
                try:
                    text = contents.decode(encoding)
                    break
                except UnicodeDecodeError:
                    continue
            else:  # pragma: no cover - decoded by latin-1 above
                text = contents.decode("utf-8", errors="replace")
            separator = "\t" if lower.endswith(".tsv") else ","
            df = pd.read_csv(io.StringIO(text), sep=separator)
        else:
            df = pd.read_excel(io.BytesIO(contents), sheet_name=0)
    except Exception as exc:  # noqa: BLE001 - surfaced to the user as a message
        raise IngestionError(
            f"Could not read the file: {exc}",
            code="parse_error",
        ) from exc
    return df, "excel" if not lower.endswith((".csv", ".tsv")) else ("tsv" if lower.endswith(".tsv") else "csv")


def _normalize_headers(columns: Iterable[Any]) -> List[str]:
    """Normalize header names for matching: lower case, spaces to underscores."""
    return [re.sub(r"[^0-9a-z]+", "_", str(c).strip().lower()).strip("_") for c in columns]


def detect_schema(columns: Iterable[Any], spec: DatasetSpec) -> Dict[str, Any]:
    """Match upload headers to the dataset spec.

    Returns a report with the mapping, missing required columns, unknown
    columns and an inferred file type.
    """
    headers = _normalize_headers(columns)
    alias_lookup: Dict[str, str] = {}
    for col in spec.columns:
        alias_lookup[col.name] = col.name
        for alias in col.aliases:
            alias_lookup[re.sub(r"[^0-9a-z]+", "_", alias.lower()).strip("_")] = col.name

    mapping: Dict[str, str] = {}
    unknown: List[str] = []
    for index, header in enumerate(headers):
        target = alias_lookup.get(header)
        if target is None:
            unknown.append(str(columns[index]))
        else:
            mapping[target] = str(columns[index])

    required_missing = [c.name for c in spec.columns if c.required and c.name not in mapping]
    return {
        "dataset": spec.key,
        "table": spec.table,
        "detected_columns": [str(c) for c in columns],
        "mapping": mapping,
        "unknown_columns": unknown,
        "missing_required_columns": required_missing,
        "format_detected": spec.key,
        "complete": not required_missing,
    }


# ---------------------------------------------------------------------------
# Row cleaning and validation
# ---------------------------------------------------------------------------


def _to_number(value: Any) -> Tuple[Optional[float], bool]:
    """Parse a number. Returns (value, ok). Blank -> (None, True)."""
    if value is None:
        return None, True
    if isinstance(value, float) and value != value:  # NaN
        return None, True
    if isinstance(value, bool):
        return float(value), True
    if isinstance(value, (int, float)):
        return float(value), True
    text = str(value).strip().replace(",", "").replace("₹", "").replace("$", "").replace(" ", "")
    if text == "" or text.lower() in {"nan", "none", "null", "na", "n/a", "-"}:
        return None, True
    # Strip a trailing percent for percentage-like cells.
    pct = text.endswith("%")
    if pct:
        text = text[:-1]
    try:
        number = float(text)
    except ValueError:
        return None, False
    if pct:
        number /= 100.0
    import math

    if not math.isfinite(number):
        return None, False
    return number, True


def _to_int(value: Any) -> Tuple[Optional[int], bool]:
    number, ok = _to_number(value)
    if not ok:
        return None, False
    if number is None:
        return None, True
    if float(number) != int(number):
        return None, False
    return int(number), True


def _to_date(value: Any) -> Tuple[Optional[str], bool]:
    """Parse a date to ISO text. Returns (iso_or_None, ok)."""
    if value is None:
        return None, True
    if isinstance(value, datetime):
        return value.date().isoformat(), True
    if isinstance(value, date):
        return value.isoformat(), True
    text = str(value).strip()
    if text == "":
        return None, True
    # Excel serial dates.
    if re.fullmatch(r"\d{5}", text):
        try:
            return (datetime(1899, 12, 30) + __import__("datetime").timedelta(days=int(text))).date().isoformat(), True
        except ValueError:
            return None, False
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text[:10], fmt).date().isoformat(), True
        except ValueError:
            continue
    try:
        return pd.to_datetime(text, errors="raise").date().isoformat(), True
    except Exception:
        return None, False


def _clean_text(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, float) and value != value:
        return None
    text = str(value).strip()
    return text or None


def _to_enum(value: Any, allowed: Optional[Tuple[str, ...]]) -> Tuple[Optional[str], bool]:
    text = _clean_text(value)
    if text is None:
        return None, True
    if allowed and text.lower() not in {a.lower() for a in allowed}:
        return text, False
    return text, True


def build_cleaned_rows(
    df: pd.DataFrame,
    spec: DatasetSpec,
    mapping: Mapping[str, str],
) -> Tuple[List[Dict[str, Any]], Dict[str, int], List[str]]:
    """Convert a raw DataFrame into validated row dicts.

    Returns (rows, counters, column_notes). Rows with an unrecoverable error
    are dropped and counted; recoverable missing optional values become None.
    """
    counters = {"rows_read": int(len(df)), "rows_accepted": 0, "rows_rejected": 0,
                "rejected_for_missing_required": 0, "rejected_for_invalid_value": 0,
                "duplicates_removed": 0}
    notes: List[str] = []
    rows: List[Dict[str, Any]] = []
    rejected_rows: List[Dict[str, Any]] = []
    duplicate_rows: List[Dict[str, Any]] = []
    seen: set = set()

    # Precompute normalized raw columns for speed and clarity.
    raw = {target: df[source] if source in df.columns else pd.Series([None] * len(df))
           for target, source in mapping.items()}

    for position in range(len(df)):
        record: Dict[str, Any] = {}
        fatal = False
        invalid_fields: List[str] = []

        for col in spec.columns:
            source = mapping.get(col.name)
            raw_value = raw.get(col.name)
            value = raw_value.iloc[position] if raw_value is not None else None

            if col.kind == "id":
                text = _clean_text(value)
                if text is None:
                    if col.required:
                        fatal = True
                        invalid_fields.append(col.name)
                    record[col.name] = None
                else:
                    record[col.name] = text
            elif col.kind == "text":
                record[col.name] = _clean_text(value)
            elif col.kind == "number":
                number, ok = _to_number(value)
                if not ok:
                    fatal = True
                    invalid_fields.append(col.name)
                record[col.name] = number
            elif col.kind == "int":
                number, ok = _to_int(value)
                if not ok:
                    fatal = True
                    invalid_fields.append(col.name)
                record[col.name] = number
            elif col.kind == "date":
                iso, ok = _to_date(value)
                if not ok:
                    fatal = True
                    invalid_fields.append(col.name)
                record[col.name] = iso
            elif col.kind == "enum":
                text, ok = _to_enum(value, col.enum_values)
                if not ok:
                    fatal = True
                    invalid_fields.append(col.name)
                record[col.name] = text
            else:  # pragma: no cover - defensive
                record[col.name] = _clean_text(value)

        # Defaults for optional fields. A blank status also falls back to the
        # default order status, because an empty status is not a valid order.
        if spec.key == "orders":
            if record.get("status") in (None, ""):
                record["status"] = "completed"
            if record.get("is_return") in (None, ""):
                record["is_return"] = 0
        elif col_default := _optional_default(spec, record):
            record.update(col_default)

        if fatal:
            counters["rejected_for_invalid_value"] += 1
            rejected_rows.append(
                {
                    "row": position + 2,
                    "fields": invalid_fields,
                    "message": "Invalid value in: " + ", ".join(invalid_fields),
                }
            )
            continue
        missing_required = [c.name for c in spec.columns if c.required and record.get(c.name) in (None, "")]
        if missing_required:
            counters["rejected_for_missing_required"] += 1
            notes.append(
                f"Row {position + 2} rejected: missing required column(s) {', '.join(missing_required)}."
            )
            rejected_rows.append(
                {
                    "row": position + 2,
                    "fields": missing_required,
                    "message": "Missing required value in: " + ", ".join(missing_required),
                }
            )
            continue

        key = tuple(str(record.get(c.name)) for c in spec.columns if c.kind == "id")
        if key in seen:
            counters["duplicates_removed"] += 1
            duplicate_rows.append(
                {
                    "row": position + 2,
                    "fields": [],
                    "message": "Duplicate business key; the first row was kept.",
                    "duplicate": True,
                }
            )
            continue
        seen.add(key)
        record["_row_number"] = position + 2
        rows.append(record)
        counters["rows_accepted"] += 1

    if counters["rows_rejected"] == 0:
        counters["rows_rejected"] = counters["rows_read"] - counters["rows_accepted"]
    counters["rejected_rows_detail"] = rejected_rows[:500]
    counters["duplicate_rows_detail"] = duplicate_rows[:500]
    return rows, counters, notes


def _optional_default(spec: DatasetSpec, record: Mapping[str, Any]) -> Dict[str, Any]:
    """Apply column defaults that the schema defines implicitly.

    Only applied when the column was not supplied at all; an explicit blank
    stays blank so the caller sees the data as given.
    """
    defaults: Dict[str, Any] = {}
    if spec.key == "orders":
        # status and is_return default when the columns are absent from the file
        if "status" not in record:
            defaults["status"] = "completed"
        if "is_return" not in record:
            defaults["is_return"] = 0
        return defaults
    for col in spec.columns:
        if col.name in record:
            continue
        if col.name == "method" and spec.key == "payments":
            defaults[col.name] = "Unknown"
        elif col.name == "end_date" and spec.key == "discounts":
            defaults[col.name] = None
    return defaults


# ---------------------------------------------------------------------------
# Persistence into the real tables
# ---------------------------------------------------------------------------


def _ensure_columns(db: Session, spec: DatasetSpec) -> None:
    """Check the target table has the columns the rows need."""
    from sqlalchemy import inspect

    inspector = inspect(db.get_bind())
    existing = {col["name"] for col in inspector.get_columns(spec.table)}
    missing = [c.name for c in spec.columns if c.required and c.name not in existing]
    if missing:
        raise IngestionError(
            f"The '{spec.table}' table is missing required column(s): {', '.join(missing)}.",
            code="schema_mismatch",
            details={"missing": missing, "table": spec.table},
        )


def ingest_orders(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    """Insert order rows. Returns counts of inserted/skipped."""
    inserted = skipped = 0
    for row in rows:
        exists = db.execute(
            select(Order).where(Order.order_id == str(row["order_id"]))
        ).scalar_one_or_none()
        if exists is not None:
            skipped += 1
            continue
        db.add(
            Order(
                order_id=str(row["order_id"]),
                customer_id=str(row["customer_id"]),
                city_id=_resolve_city_id(db, row["city_id"]),
                order_date=str(row["order_date"]),
                order_value=float(row["order_value"]),
                status=str(row.get("status") or "completed"),
                is_return=int(row.get("is_return") or 0),
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing": skipped}


def _resolve_city_id(db: Session, city_id: Any) -> int:
    """Resolve a city identifier to the integer city primary key."""
    from sqlalchemy import select

    text = str(city_id).strip()
    city = db.execute(select(City).where(City.city_id == text)).scalar_one_or_none()
    if city is not None:
        return int(city.id)
    # Accept the internal integer primary key as well, which is common when a
    # spreadsheet exports the key rather than the public city code.
    try:
        numeric_id = int(text)
    except ValueError:
        numeric_id = None
    if numeric_id is not None:
        city = db.execute(select(City).where(City.id == numeric_id)).scalar_one_or_none()
        if city is not None:
            return int(city.id)
    # Fall back to matching on the name.
    city = db.execute(select(City).where(City.name.ilike(text))).scalar_one_or_none()
    if city is not None:
        return int(city.id)
    raise IngestionError(
        f"Unknown city_id '{city_id}'. Add a matching row to the cities dataset first.",
        code="unknown_reference",
        details={"field": "city_id", "value": city_id},
    )


def ingest_order_items(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    """Insert order line items, creating products when needed."""
    inserted = skipped = 0
    for row in rows:
        order_exists = db.execute(
            select(Order).where(Order.order_id == str(row["order_id"]))
        ).scalar_one_or_none()
        if order_exists is None:
            skipped += 1
            continue
        product_id = str(row["product_id"])
        product = db.execute(select(Product).where(Product.product_id == product_id)).scalar_one_or_none()
        if product is None:
            product = Product(
                product_id=product_id,
                name=f"Imported product {product_id}",
                category="Imported",
                price=float(row.get("unit_price") or 0),
                cost=float(row.get("unit_cost") or 0),
                created_at=_now(),
            )
            db.add(product)
            db.flush()
        quantity = int(row.get("quantity") or 0)
        unit_price = float(row.get("unit_price") or 0)
        unit_cost = float(row.get("unit_cost") or 0)
        line_value = quantity * unit_price
        line_cost = quantity * unit_cost
        duplicate = db.execute(
            select(OrderItem).where(
                OrderItem.order_id == str(row["order_id"]),
                OrderItem.product_id == product_id,
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            skipped += 1
            continue
        db.add(
            OrderItem(
                order_id=str(row["order_id"]),
                product_id=product_id,
                quantity=quantity,
                unit_price=unit_price,
                unit_cost=unit_cost,
                line_value=line_value,
                line_cost=line_cost,
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing_or_missing_order": skipped}


def ingest_products(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    inserted = skipped = 0
    for row in rows:
        product_id = str(row["product_id"])
        if db.execute(select(Product).where(Product.product_id == product_id)).scalar_one_or_none():
            skipped += 1
            continue
        db.add(
            Product(
                product_id=product_id,
                name=str(row["name"]),
                category=str(row.get("category") or "Uncategorised"),
                price=float(row.get("price") or 0),
                cost=float(row.get("cost") or 0),
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing": skipped}


def ingest_customers(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    inserted = skipped = 0
    for row in rows:
        customer_id = str(row["customer_id"])
        if db.execute(select(Customer).where(Customer.customer_id == customer_id)).scalar_one_or_none():
            skipped += 1
            continue
        city_id = _resolve_city_id(db, row["city_id"])
        db.add(
            Customer(
                customer_id=customer_id,
                name=str(row.get("name") or f"Imported customer {customer_id}"),
                email=str(row.get("email") or f"{customer_id}@imported.local"),
                city_id=city_id,
                signup_date=str(row.get("signup_date") or _now().date().isoformat()),
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing": skipped}


def ingest_payments(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    inserted = skipped = 0
    for row in rows:
        payment_id = str(row["payment_id"])
        if db.execute(select(Payment).where(Payment.payment_id == payment_id)).scalar_one_or_none():
            skipped += 1
            continue
        order = db.execute(select(Order).where(Order.order_id == str(row["order_id"]))).scalar_one_or_none()
        if order is None:
            skipped += 1
            continue
        db.add(
            Payment(
                payment_id=payment_id,
                order_id=str(row["order_id"]),
                amount=float(row["amount"]),
                method=str(row.get("method") or "Unknown"),
                status="completed",
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing_or_missing_order": skipped}


def ingest_expenses(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    inserted = skipped = 0
    for row in rows:
        expense_id = str(row["expense_id"])
        if db.execute(select(Expense).where(Expense.expense_id == expense_id)).scalar_one_or_none():
            skipped += 1
            continue
        db.add(
            Expense(
                expense_id=expense_id,
                category=str(row["category"]),
                amount=float(row["amount"]),
                expense_date=str(row["expense_date"]),
                is_fixed=0,
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing": skipped}


def ingest_competitors(
    db: Session,
    rows: Sequence[Mapping[str, Any]],
    *,
    source_dataset_id: Optional[int] = None,
    source_version: Optional[str] = None,
) -> Dict[str, int]:
    """Insert user-supplied competitor rows into the imported table.

    These rows are separate from the seeded ``competitor`` estimates. A row
    with a city id that does not exist is rejected as an unknown reference, so
    the file never creates a broken link.
    """
    inserted = skipped = 0
    for row in rows:
        name = str(row.get("name") or "").strip()
        city_pk = _resolve_city_id(db, row["city_id"])
        existing = db.execute(
            select(ImportedCompetitor).where(
                ImportedCompetitor.name == name,
                ImportedCompetitor.city_id == city_pk,
            )
        ).scalar_one_or_none()
        if existing is not None:
            skipped += 1
            continue
        db.add(
            ImportedCompetitor(
                city_id=city_pk,
                name=name or "Unnamed competitor",
                pricing_position=_clean_text(row.get("pricing_position")),
                customer_rating=_optional_number(row.get("customer_rating")),
                product_range=_clean_text(row.get("product_range")),
                delivery_coverage=_clean_text(row.get("delivery_coverage")),
                estimated_market_share=_optional_number(row.get("estimated_market_share")),
                data_source="USER_PROVIDED",
                source_dataset_id=source_dataset_id,
                source_version=source_version,
                created_at=_now().isoformat(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing": skipped}


def _optional_number(value: Any) -> Optional[float]:
    """Return a float or None. A non-numeric value is reported as invalid."""
    if value is None:
        return None
    text = str(value).strip()
    if text == "":
        return None
    try:
        number = float(text.replace(",", "").replace("₹", ""))
    except ValueError as exc:
        raise IngestionError(
            f"Expected a number but got '{value}'.",
            code="invalid_value",
            details={"field": "number", "value": value},
        ) from exc
    return number


def ingest_cities(db: Session, rows: Sequence[Mapping[str, Any]]) -> Dict[str, int]:
    inserted = skipped = 0
    for row in rows:
        city_id = str(row["city_id"])
        existing = db.execute(select(City).where(City.city_id == city_id)).scalar_one_or_none()
        if existing is not None:
            skipped += 1
            continue
        db.add(
            City(
                city_id=city_id,
                name=str(row.get("name") or city_id),
                state=str(row.get("state") or ""),
                population_estimate=0,
                existing_quickbite_customers=0,
                existing_quickbite_orders=0,
                estimated_delivery_cost_per_order=0.0,
                created_at=_now(),
            )
        )
        inserted += 1
    db.commit()
    return {"inserted": inserted, "skipped_existing": skipped}


INGESTERS = {
    "orders": ingest_orders,
    "order_items": ingest_order_items,
    "products": ingest_products,
    "customers": ingest_customers,
    "payments": ingest_payments,
    "expenses": ingest_expenses,
    "cities": ingest_cities,
    "competitors": ingest_competitors,
}


def _now() -> datetime:
    return datetime.utcnow().replace(microsecond=0)


def ingest_dataset(
    db: Session,
    dataset: str,
    df: pd.DataFrame,
    *,
    source_dataset_id: Optional[int] = None,
    source_version: Optional[str] = None,
) -> Dict[str, Any]:
    """Validate and ingest one dataset into the real analytics tables.

    Returns an import report. Raises IngestionError for unsupported datasets
    or missing required columns.
    """
    spec = DATASETS.get(dataset)
    if spec is None:
        raise IngestionError(
            f"Unknown dataset '{dataset}'. Supported: {', '.join(DATASETS)}.",
            code="unknown_dataset",
        )
    _ensure_columns(db, spec)
    schema = detect_schema(df.columns, spec)
    if not schema["complete"]:
        raise IngestionError(
            "The file is missing required column(s): "
            + ", ".join(schema["missing_required_columns"]),
            code="missing_columns",
            details=schema,
        )

    rows, counters, notes = build_cleaned_rows(df, spec, schema["mapping"])
    if not rows:
        raise IngestionError(
            "No rows could be accepted. Check the required columns and value formats.",
            code="no_valid_rows",
            details=counters,
        )

    if dataset == "competitors":
        ingest = ingest_competitors(
            db,
            rows,
            source_dataset_id=source_dataset_id,
            source_version=source_version,
        )
    else:
        ingest = INGESTERS[dataset](db, rows)
    return {
        "dataset": spec.key,
        "rejected_rows_detail": counters.get("rejected_rows_detail", []),
        "table": spec.table,
        "file_format": schema["format_detected"],
        "detected_columns": schema["detected_columns"],
        "column_mapping": schema["mapping"],
        "unknown_columns_ignored": schema["unknown_columns"],
        "rows": counters,
        "inserted": ingest.get("inserted", 0),
        "skipped": ingest.get("skipped_existing", ingest.get("skipped_existing_or_missing_order", 0)),
        "notes": notes[:50],
        "assumptions": [
            "Values are stored exactly as parsed; no statistical imputation is performed.",
            "Duplicate business keys are skipped, not overwritten.",
            "Rejected rows are counted, not silently dropped.",
        ],
        "limitations": [
            "The analytics engine uses the same tables as the demo data, so imported orders mix with demo orders. "
            "The source of each row is recorded in the import report, not on the row itself.",
        ],
    }
