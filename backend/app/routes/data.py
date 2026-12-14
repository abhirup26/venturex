"""
Data import & management router.

Handles CSV/Excel upload, preview, validation, missing-value and duplicate
detection, and clean-data download. Wired to pandas-based validation in a
later phase.
"""

from typing import Optional
import io

from fastapi import APIRouter, UploadFile, File, Query

router = APIRouter()


@router.post("/data/upload")
async def upload_data(
    file: UploadFile = File(...),
    dataset: str = Query(..., description="Dataset name: customers, orders, products, payments, discounts, deliveries, expenses, competitors, cities"),
):
    import chardet

    contents = await file.read()
    encoding = chardet.detect(contents)["encoding"] or "utf-8"

    try:
        import pandas as pd
        if file.filename.endswith(".csv"):
            text = contents.decode(encoding)
            df = pd.read_csv(io.StringIO(text))
        else:
            import io
            df = pd.read_excel(io.BytesIO(contents))
    except Exception:
        return {"error": "Could not parse file. Check that it is a valid CSV or Excel file."}

    headers = list(df.columns)
    row_count = len(df)
    first_col = headers[0] if headers else None

    missing = {
        col: int(df[col].isna().sum() + (df[col].astype(str).str.strip() == "").sum())
        for col in headers
    }

    duplicates = int(df[first_col].duplicated().sum()) if first_col else 0

    expected_columns = {
        "customers": ["customer_id", "name", "email", "city_id", "signup_date"],
        "orders": ["order_id", "customer_id", "city_id", "order_date", "order_value", "status"],
        "products": ["product_id", "name", "category", "price", "cost"],
        "payments": ["payment_id", "order_id", "amount", "method"],
        "discounts": ["discount_id", "campaign_name", "discount_type", "value", "start_date", "end_date"],
        "deliveries": ["delivery_id", "order_id", "delivery_fee", "delivery_cost", "delivery_time_minutes"],
        "expenses": ["expense_id", "category", "amount", "expense_date"],
        "competitors": ["competitor_id", "city_id", "name", "estimated_market_share", "estimated_customers", "estimated_revenue"],
        "cities": ["city_id", "name", "state", "population_estimate", "estimated_delivery_cost_per_order"],
    }.get(dataset, [])

    return {
        "filename": file.filename,
        "dataset": dataset,
        "headers": headers,
        "rowCount": row_count,
        "missing": missing,
        "duplicates": duplicates,
        "expectedColumns": expected_columns,
        "preview": df.head(20).to_dict(orient="records"),
        "missingCount": sum(missing.values()),
        "demo": True,
    }


@router.get("/data/clean")
async def download_clean_data(
    dataset: str = Query(...),
):
    return {"message": "Cleaned data download would be generated here.", "demo": True}


@router.get("/data/status")
async def data_status():
    return {"demo": True, "message": "No custom datasets uploaded yet. Upload through /api/data/upload."}
