from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Optional

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session


def load_orders(db: Session) -> pd.DataFrame:
    query = """
        SELECT o.order_id, o.customer_id, o.city_id, o.order_date, o.order_value, o.status, o.is_return,
               c.name AS city_name
        FROM orders o
        LEFT JOIN city c ON c.id = o.city_id
        WHERE o.is_return = 0
    """
    df = pd.read_sql_query(query, db.bind)
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    df = df[df["order_date"].notna()]
    return df


def load_order_items(db: Session) -> pd.DataFrame:
    query = """
        SELECT oi.order_id, oi.product_id, oi.quantity, oi.line_value, oi.line_cost, p.name, p.category
        FROM order_item oi
        JOIN product p ON p.product_id = oi.product_id
    """
    df = pd.read_sql_query(query, db.bind)
    return df


def daily_revenue(db: Session, city_id: Optional[int] = None, category: Optional[str] = None) -> pd.DataFrame:
    orders = load_orders(db)
    if city_id is not None:
        orders = orders[orders["city_id"] == city_id]
    if category is not None:
        # restrict to orders containing that category
        items = load_order_items(db)
        products = items[items["category"] == category]
        order_ids = set(products["order_id"].tolist())
        orders = orders[orders["order_id"].isin(order_ids)]
    daily = (
        orders.assign(day=orders["order_date"].dt.date)
        .groupby("day", as_index=False)["order_value"]
        .sum()
        .rename(columns={"order_value": "revenue"})
    )
    daily["day"] = pd.to_datetime(daily["day"])
    daily = daily.sort_values("day").reset_index(drop=True)
    # Fill missing dates with zero revenue.
    if not daily.empty:
        full_range = pd.date_range(daily["day"].min(), daily["day"].max(), freq="D")
        daily = daily.set_index("day").reindex(full_range, fill_value=0.0).rename_axis("day").reset_index()
    return daily
