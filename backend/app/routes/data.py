"""Data import & management router.

Handles CSV/Excel upload, schema detection, column mapping, validation,
cleaning and storage into the real analytics tables.

The upload is a write, not a preview: accepted rows are committed to the
matching VentureX table and immediately visible to the analytics endpoints.
Invalid rows are reported, not silently dropped.
"""

from __future__ import annotations

import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse, Response

from app.api.deps import envelope, get_db
from app.database.session import SessionLocal
from app.services.ingestion_service import (
    DATASETS,
    SUPPORTED_FORMATS,
    IngestionError,
    _read_table,
    detect_schema,
    ingest_dataset,
)

router = APIRouter(prefix="/data", tags=["data"])


def _parse_upload(file: UploadFile) -> tuple[pd.DataFrame, str]:
    contents = file.file.read() if hasattr(file.file, "read") else b""
    if not contents:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    filename = file.filename or "upload.csv"
    return _read_table(filename, contents)


@router.post("/upload")
def upload_data(
    file: UploadFile = File(...),
    dataset: str = Query(..., description="Dataset to ingest: " + ", ".join(DATASETS)),
):
    """Validate an upload, then commit it to the analytics tables.

    The file is read twice from the same bytes: once for validation and once
    for writing, so the rows that were checked are the rows that are written.
    Invalid rows are counted and reported, never silently dropped.
    """
    import logging

    from app.datasets.processing import persist_upload, process_upload

    logger = logging.getLogger("app.data_import")

    session = SessionLocal()
    try:
        contents = file.file.read() if hasattr(file.file, "read") else b""
        if not contents:
            raise HTTPException(status_code=400, detail="The uploaded file is empty.")
        filename = file.filename or "upload.csv"

        spec = DATASETS.get(dataset)
        if spec is None:
            raise HTTPException(
                status_code=400,
                detail=f"Unknown dataset '{dataset}'. Supported: {', '.join(DATASETS)}.",
            )
        try:
            result = process_upload(filename, contents, dataset)
        except IngestionError as exc:
            if exc.code == "missing_columns":
                # Missing required columns: nothing is written, and the
                # response keeps the old shape the UI already reads.
                frame, _ = _read_table(filename, contents)
                assert DATASETS[dataset] is not None
                schema = detect_schema(frame.columns, DATASETS[dataset])
                return envelope(
                    {
                        "status": "rejected",
                        "dataset": dataset,
                        "table": DATASETS[dataset].table,
                        "filename": filename,
                        "detected_columns": schema["detected_columns"],
                        "column_mapping": schema["mapping"],
                        "unknown_columns_ignored": schema["unknown_columns"],
                        "missing_required_columns": schema["missing_required_columns"],
                        "rows": {"rows_read": int(len(frame)), "rows_accepted": 0, "rows_rejected": int(len(frame))},
                        "limitations": [
                            "Nothing was written to the database. Add the missing required columns and upload again."
                        ],
                    },
                    meta={"http_status": 400},
                )
            raise
        if not result.preview:
            return _error(
                IngestionError(
                    "No valid rows were found in the file.",
                    code="no_valid_rows",
                    details={"rows_total": result.rows_total},
                ),
                422,
            )

        report = persist_upload(filename, contents, result, session)
        session.commit()
        return envelope(
            {
                "status": "ingested",
                "filename": filename,
                "dataset": result.dataset,
                "table": result.table,
                "category": result.category,
                "format": result.format,
                "bytes": result.bytes,
                "sha256": result.sha256,
                "quality": {
                    "score": result.quality.get("score"),
                    "grade": result.quality.get("grade"),
                    "components": result.quality.get("components"),
                },
                "rows": {
                    "rows_read": result.rows_total,
                    "rows_valid": result.rows_valid,
                    "rows_invalid": result.rows_invalid,
                    "rows_duplicate": result.rows_duplicate,
                    "rejected": report["rows"].get("rejected_rows_detail", [])[:50],
                },
                "detected_columns": result.schema["detected_columns"],
                "column_mapping": result.schema["mapping"],
                "unknown_columns_ignored": result.schema["unknown_columns"],
                "missing_required_columns": result.schema["missing_required_columns"],
                "inserted": report["inserted"],
                "skipped": report["skipped"],
                "notes": report.get("notes", []),
                "assumptions": report.get("assumptions", []),
                "limitations": report.get("limitations", []),
                "message": (
                    f"{result.rows_valid} valid row(s) checked; "
                    f"{report['inserted']} written to {result.table}; "
                    f"{result.rows_invalid} invalid and {result.rows_duplicate} duplicate row(s) reported."
                ),
            },
            meta={"dataset": result.dataset, "file_format": result.format},
        )
    except IngestionError as exc:
        status = 422 if exc.code in {"missing_columns", "no_valid_rows", "unknown_reference", "schema_mismatch"} else 400
        return _error(exc, status)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 - log and return a safe message
        session.rollback()
        logger.exception("Dataset upload failed")
        return _error(IngestionError("The dataset could not be imported.", code="import_failed"), 500)
    finally:
        session.close()


def _rejected(schema: Dict[str, Any], dataset: str, filename: str, rows: int, status: int):
    return envelope(
        {
            "status": "rejected",
            "dataset": dataset,
            "filename": filename,
            "detected_columns": schema["detected_columns"],
            "column_mapping": schema["mapping"],
            "unknown_columns_ignored": schema["unknown_columns"],
            "missing_required_columns": schema["missing_required_columns"],
            "rows": {"rows_read": rows, "rows_accepted": 0, "rows_rejected": rows},
            "limitations": [
                "Nothing was written to the database. Add the missing required columns and upload again."
            ],
        },
        meta={"http_status": status},
    )


def _error(exc: IngestionError, status: int):
    return envelope(
        {
            "status": "error",
            "code": exc.code,
            "message": exc.message,
            "details": exc.details,
            "limitations": [
                "No rows were written when the import failed before committing.",
            ],
        },
        meta={"http_status": status},
    )


@router.get("/clean")
def download_clean_data(
    dataset: str = Query(..., description="Dataset name to export as cleaned CSV."),
    limit: int = Query(100000, ge=1, le=1000000),
):
    """Return a cleaned CSV download for a dataset.

    Cleaning follows the same rules as ingestion: whitespace trimmed, blank
    numbers to empty, dates normalized to ISO, and duplicate business keys
    removed (first occurrence kept).
    """
    from sqlalchemy import select

    from app.database.sa_models import (
        City,
        Customer,
        Discount,
        Expense,
        Order,
        OrderItem,
        Payment,
        Product,
    )

    spec = DATASETS.get(dataset)
    if spec is None:
        raise HTTPException(status_code=400, detail=f"Unknown dataset '{dataset}'.")

    session = SessionLocal()
    try:
        if dataset == "orders":
            stmt = select(Order).order_by(Order.id).limit(limit)
            records = [
                {
                    "order_id": r.order_id,
                    "customer_id": r.customer_id,
                    "city_id": r.city_id,
                    "order_date": r.order_date[:10],
                    "order_value": r.order_value,
                    "status": r.status,
                    "is_return": r.is_return,
                }
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "order_items":
            stmt = select(OrderItem).order_by(OrderItem.id).limit(limit)
            records = [
                {
                    "order_id": r.order_id,
                    "product_id": r.product_id,
                    "quantity": r.quantity,
                    "unit_price": r.unit_price,
                    "unit_cost": r.unit_cost,
                    "line_value": r.line_value,
                    "line_cost": r.line_cost,
                }
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "products":
            stmt = select(Product).order_by(Product.id).limit(limit)
            records = [
                {
                    "product_id": r.product_id,
                    "name": r.name,
                    "category": r.category,
                    "price": r.price,
                    "cost": r.cost,
                }
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "customers":
            stmt = select(Customer).order_by(Customer.id).limit(limit)
            records = [
                {
                    "customer_id": r.customer_id,
                    "name": r.name,
                    "email": r.email,
                    "city_id": r.city_id,
                    "signup_date": r.signup_date[:10],
                }
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "payments":
            stmt = select(Payment).order_by(Payment.id).limit(limit)
            records = [
                {
                    "payment_id": r.payment_id,
                    "order_id": r.order_id,
                    "amount": r.amount,
                    "method": r.method,
                }
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "expenses":
            stmt = select(Expense).order_by(Expense.id).limit(limit)
            records = [
                {
                    "expense_id": r.expense_id,
                    "category": r.category,
                    "amount": r.amount,
                    "expense_date": r.expense_date[:10],
                }
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "cities":
            stmt = select(City).order_by(City.id).limit(limit)
            records = [
                {"city_id": r.city_id, "name": r.name, "state": r.state}
                for r in session.execute(stmt).scalars()
            ]
        elif dataset == "discounts":
            stmt = select(Discount).order_by(Discount.id).limit(limit)
            records = [
                {
                    "discount_id": r.discount_id,
                    "campaign_name": r.campaign_name,
                    "discount_type": r.discount_type,
                    "value": r.value,
                    "start_date": r.start_date[:10],
                    "end_date": (r.end_date or "")[:10] or "",
                }
                for r in session.execute(stmt).scalars()
            ]
        else:  # pragma: no cover - guarded above
            raise HTTPException(status_code=400, detail=f"Unsupported dataset '{dataset}'.")

        frame = pd.DataFrame(records)
        if dataset in {"orders", "order_items", "products", "customers", "payments", "expenses", "cities", "discounts"}:
            key_col = {
                "orders": "order_id",
                "order_items": "order_id",
                "products": "product_id",
                "customers": "customer_id",
                "payments": "payment_id",
                "expenses": "expense_id",
                "cities": "city_id",
                "discounts": "discount_id",
            }[dataset]
            before = len(frame)
            frame = frame.drop_duplicates(subset=[key_col], keep="first")
            if len(frame) != before:
                frame.attrs["duplicates_removed"] = before - len(frame)
        else:  # order_items key on order+product
            before = len(frame)
            frame = frame.drop_duplicates(subset=["order_id", "product_id"], keep="first")
            frame.attrs["duplicates_removed"] = before - len(frame)

        for column in frame.columns:
            if frame[column].dtype.kind in "if":
                continue
            frame[column] = frame[column].apply(
                lambda v: None if v is None or (isinstance(v, float) and v != v) else str(v).strip()
            )
        if "order_date" in frame.columns:
            frame["order_date"] = pd.to_datetime(frame["order_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        if "expense_date" in frame.columns:
            frame["expense_date"] = pd.to_datetime(frame["expense_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        if "start_date" in frame.columns:
            frame["start_date"] = pd.to_datetime(frame["start_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        if "end_date" in frame.columns:
            frame["end_date"] = pd.to_datetime(frame["end_date"], errors="coerce").dt.strftime("%Y-%m-%d")

        csv_text = frame.to_csv(index=False)
        body = csv_text.encode("utf-8")
        headers = {
            "Content-Disposition": (
                f"attachment; filename=\"clean_{dataset}_{datetime.now(timezone.utc):%Y%m%d}.csv\""
            ),
            "X-Row-Count": str(len(frame)),
        }
        if "duplicates_removed" in frame.attrs:
            headers["X-Duplicates-Removed"] = str(frame.attrs["duplicates_removed"])
        return Response(content=body, media_type="text/csv", headers=headers)
    finally:
        session.close()


@router.get("/status")
def data_status():
    """Report whether any dataset has been imported into this database."""
    from sqlalchemy import func, select

    from app.database.sa_models import Order

    session = SessionLocal()
    try:
        orders = session.execute(select(func.count(Order.id))).scalar_one() or 0
        return envelope(
            {
                "demo_orders_present": True,
                "orders_in_database": orders,
                "note": (
                    "The demo database contains seeded data. Imported rows add to it and are "
                    "not tagged by source on the row itself; the import report records what was written."
                ),
                "supported_datasets": sorted(DATASETS),
            }
        )
    finally:
        session.close()