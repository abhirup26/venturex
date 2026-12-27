from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import inspect, text

from app.core.config import settings
from app.database.session import engine

_TABLE_READY = False
_ENSURE_LOCK = threading.Lock()
_PG_ADVISORY_LOCK_KEY = 742913501


def _ensure_table() -> None:
    """Create the prediction cache table once, safely across threads and processes.

    The table is normally created by the Alembic migration. This fallback keeps
    SQLite tests and upgraded databases working. A process lock plus a
    PostgreSQL transaction-level advisory lock prevents concurrent CREATE TABLE
    statements from racing on ``pg_type`` when several ML requests arrive at the
    same time on a fresh database.
    """
    global _TABLE_READY
    if _TABLE_READY:
        return
    with _ENSURE_LOCK:
        if _TABLE_READY:
            return
        with engine.begin() as connection:
            if connection.dialect.name == "postgresql":
                connection.execute(
                    text("SELECT pg_advisory_xact_lock(:key)"), {"key": _PG_ADVISORY_LOCK_KEY}
                )
            connection.execute(
                text(
                    """
                    CREATE TABLE IF NOT EXISTS ml_prediction_cache (
                        cache_key TEXT PRIMARY KEY,
                        model_name TEXT,
                        model_version TEXT,
                        payload TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL
                    )
                    """
                )
            )
            connection.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_ml_prediction_cache_expires "
                    "ON ml_prediction_cache(expires_at)"
                )
            )
            # ML-related indexes for repeated read queries.
            existing_tables = set(inspect(connection).get_table_names())
            if "orders" in existing_tables:
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_orders_customer_id ON orders(customer_id)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_orders_order_date ON orders(order_date)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_orders_status ON orders(status)"))
            if "order_item" in existing_tables:
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_order_item_order_id ON order_item(order_id)"))
                connection.execute(text("CREATE INDEX IF NOT EXISTS ix_order_item_product_id ON order_item(product_id)"))
        _TABLE_READY = True


def _model_file_version(model_name: str) -> str:
    from app.ml.model_store import model_path

    path = model_path(model_name)
    if not path.exists():
        return "missing"
    return str(int(path.stat().st_mtime))


def _database_version() -> str:
    try:
        with engine.connect() as connection:
            row = connection.execute(
                text("SELECT COUNT(*), COALESCE(MAX(order_date), '') FROM orders")
            ).fetchone()
        return f"{row[0]}:{row[1]}"
    except Exception:
        return "unknown"


def make_key(model_name: str, params: dict) -> str:
    version_payload = {
        "model_name": model_name,
        "params": params,
        "model_file_version": _model_file_version(model_name),
        "database_version": _database_version(),
    }
    return hashlib.sha256(json.dumps(version_payload, sort_keys=True).encode()).hexdigest()


def get(model_name: str, params: dict) -> Optional[Any]:
    _ensure_table()
    key = make_key(model_name, params)
    now = datetime.utcnow().isoformat()
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT payload, expires_at FROM ml_prediction_cache WHERE cache_key = :key"),
            {"key": key},
        ).fetchone()
    if row is None:
        return None
    if row[1] < now:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM ml_prediction_cache WHERE cache_key = :key"), {"key": key})
        return None
    return json.loads(row[0])


def set_value(model_name: str, params: dict, value: Any, model_version: str, ttl_seconds: int = 300) -> None:
    _ensure_table()
    key = make_key(model_name, params)
    now = datetime.utcnow()
    expires = (now + timedelta(seconds=ttl_seconds)).isoformat()
    payload = json.dumps(value, default=str)
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO ml_prediction_cache (cache_key, model_name, model_version, payload, created_at, expires_at)
                VALUES (:key, :model_name, :model_version, :payload, :created_at, :expires_at)
                ON CONFLICT(cache_key) DO UPDATE SET
                    model_name=excluded.model_name,
                    model_version=excluded.model_version,
                    payload=excluded.payload,
                    created_at=excluded.created_at,
                    expires_at=excluded.expires_at
                """
            ),
            {
                "key": key,
                "model_name": model_name,
                "model_version": model_version,
                "payload": payload,
                "created_at": now.isoformat(),
                "expires_at": expires,
            },
        )


def clear_all() -> None:
    _ensure_table()
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM ml_prediction_cache"))


def clear_model(model_name: str) -> None:
    _ensure_table()
    with engine.begin() as connection:
        connection.execute(
            text("DELETE FROM ml_prediction_cache WHERE model_name = :model_name"),
            {"model_name": model_name},
        )
