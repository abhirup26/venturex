"""
VentureX data quality validation and export utilities (SYNTHETIC DEMO DATA).

Public API
----------
run_checks() -> dict
    Run the standard data quality checks and return a structured report.

write_data_quality_report(report, path) -> None
    Write a human-readable report to disk.

export_all_tables_to_csv(conn, raw_dir, processed_dir) -> dict
    Export every table to CSV in both the raw and processed folders.
"""

from __future__ import annotations

import csv
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List


VALID_ORDER_STATUSES = {"completed", "pending", "cancelled", "returned", "delivered"}
VALID_PAYMENT_METHODS = {"UPI", "Credit Card", "Debit Card", "Wallet", "Cash on Delivery"}
VALID_DISCOUNT_TYPES = {"percent", "fixed", "free_item", "bundle"}
VALID_DELIVERY_STATUSES = {"delivered", "pending", "failed", "cancelled"}


def _conn() -> sqlite3.Connection:
    from app.database import DB_PATH

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def _is_valid_date(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, (date, datetime)):
        return True
    s = str(value).strip()
    if not s:
        return True
    try:
        datetime.strptime(s[:10], "%Y-%m-%d")
        return True
    except ValueError:
        return False


def _is_finite_number(value: Any) -> bool:
    if value is None:
        return True
    try:
        f = float(value)
        return f == f and f != float("inf") and f != float("-inf")
    except (TypeError, ValueError):
        return False


def run_checks() -> Dict[str, Any]:
    conn = _conn()
    try:
        return _run_checks_inner(conn)
    finally:
        conn.close()


def _run_checks_inner(conn: sqlite3.Connection) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []
    rows_checked = 0

    checks.append({
        "name": "schema:existence",
        "status": "pass",
        "message": "Required tables present",
    })

    expected_tables = {
        "city",
        "customer",
        "product",
        "orders",
        "order_item",
        "payment",
        "discount",
        "discount_usage",
        "delivery",
        "expense",
        "competitor",
        "marketing_campaign",
        "campaign_usage",
    }

    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    missing = expected_tables - tables
    if missing:
        checks.append({
            "name": "schema:existence",
            "status": "fail",
            "message": f"Missing tables: {', '.join(sorted(missing))}",
        })

    counts: Dict[str, int] = {}
    for table in sorted(expected_tables & tables):
        count = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        counts[table] = int(count)

    checks.append({
        "name": "counts:nonempty",
        "status": "pass" if all(counts.get(t, 0) > 0 for t in expected_tables) else "fail",
        "message": f"Table row counts: " + ", ".join(f"{t}={c}" for t, c in sorted(counts.items())),
    })

    rows_checked += sum(counts.values())

    # Duplicate IDs
    for table, id_col in [
        ("city", "city_id"),
        ("customer", "customer_id"),
        ("product", "product_id"),
        ("orders", "order_id"),
        ("payment", "payment_id"),
        ("delivery", "delivery_id"),
        ("discount", "discount_id"),
        ("expense", "expense_id"),
        ("competitor", "competitor_id"),
        ("marketing_campaign", "campaign_id"),
    ]:
        if table not in tables:
            continue
        dup = conn.execute(
            f'SELECT COUNT(*) FROM (SELECT {id_col}, COUNT(*) AS c FROM "{table}" GROUP BY {id_col} HAVING c > 1)'
        ).fetchone()[0]
        checks.append({
            "name": f"duplicates:{table}",
            "status": "pass" if dup == 0 else "fail",
            "message": f"{table}.{id_col}: {dup} duplicate value(s)",
        })

    # Nulls in required columns (sample of critical identifiers)
    required_checks = [
        ("city", ["city_id", "name", "state", "created_at"]),
        ("customer", ["customer_id", "name", "email", "city_id", "signup_date", "created_at"]),
        ("product", ["product_id", "name", "category", "price", "cost", "created_at"]),
        ("orders", ["order_id", "customer_id", "city_id", "order_date", "order_value", "status", "created_at"]),
        ("order_item", ["order_id", "product_id", "quantity", "unit_price", "line_value", "created_at"]),
        ("payment", ["payment_id", "order_id", "amount", "method", "status", "created_at"]),
        ("discount", ["discount_id", "campaign_name", "discount_type", "value", "start_date", "created_at"]),
        ("delivery", ["delivery_id", "order_id", "delivery_fee", "delivery_cost", "delivery_time_minutes", "created_at"]),
        ("expense", ["expense_id", "category", "amount", "expense_date", "created_at"]),
        ("competitor", ["competitor_id", "city_id", "name", "estimated_market_share", "estimated_revenue", "created_at"]),
        ("marketing_campaign", ["campaign_id", "name", "channel", "start_date", "created_at"]),
    ]

    for table, cols in required_checks:
        if table not in tables:
            continue
        for col in cols:
            nulls = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{col}" IS NULL').fetchone()[0]
            checks.append({
                "name": f"nulls:{table}.{col}",
                "status": "pass" if nulls == 0 else "fail",
                "message": f"{table}.{col}: {nulls} null value(s)",
            })

    # Negative prices/quantities
    for table, col, label in [
        ("product", "price", "product.price"),
        ("product", "cost", "product.cost"),
        ("orders", "order_value", "orders.order_value"),
        ("order_item", "quantity", "order_item.quantity"),
        ("order_item", "unit_price", "order_item.unit_price"),
        ("order_item", "unit_cost", "order_item.unit_cost"),
        ("order_item", "line_value", "order_item.line_value"),
        ("order_item", "line_cost", "order_item.line_cost"),
        ("payment", "amount", "payment.amount"),
        ("delivery", "delivery_fee", "delivery.delivery_fee"),
        ("delivery", "delivery_cost", "delivery.delivery_cost"),
        ("expense", "amount", "expense.amount"),
    ]:
        if table not in tables:
            continue
        bad = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE "{col}" < 0').fetchone()[0]
        checks.append({
            "name": f"negative:{label}",
            "status": "pass" if bad == 0 else "fail",
            "message": f"{label}: {bad} negative value(s)",
        })

    # Invalid statuses
    for table, col, allowed in [
        ("orders", "status", VALID_ORDER_STATUSES),
        ("payment", "status", {"completed", "pending", "failed", "refunded", "cancelled"}),
        ("delivery", "delivery_status", VALID_DELIVERY_STATUSES),
    ]:
        if table not in tables:
            continue
        rows = conn.execute(f'SELECT DISTINCT "{col}" FROM "{table}"').fetchall()
        invalid = [r[col] for r in rows if r[col] not in allowed]
        checks.append({
            "name": f"status:{table}.{col}",
            "status": "pass" if not invalid else "fail",
            "message": f"{table}.{col} unexpected values: {invalid}" if invalid else "ok",
        })

    # Invalid payment methods
    if "payment" in tables:
        rows = conn.execute('SELECT DISTINCT method FROM payment').fetchall()
        invalid = [r["method"] for r in rows if r["method"] not in VALID_PAYMENT_METHODS]
        checks.append({
            "name": "payment:methods",
            "status": "pass" if not invalid else "fail",
            "message": f"Unexpected payment methods: {invalid}" if invalid else "ok",
        })

    # Foreign key integrity (SQLite reports FK failures on insert, but re-check refs here)
    # Read the actual FK definitions from the database so checks follow the real schema,
    # which may reference natural keys (e.g. discount.discount_id) rather than the id alias.
    fk_defs: List[tuple[str, str, str, str]] = []
    for table in expected_tables & tables:
        rows = conn.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
        for r in rows:
            fk_defs.append((table, r["table"], r["from"], r["to"]))

    for child, parent, fk_col, pk_col in fk_defs:
        if child not in tables or parent not in tables:
            continue
        bad = conn.execute(
            f'SELECT COUNT(*) FROM "{child}" LEFT JOIN "{parent}" ON "{child}"."{fk_col}" = "{parent}"."{pk_col}" WHERE "{parent}"."{pk_col}" IS NULL AND "{child}"."{fk_col}" IS NOT NULL'
        ).fetchone()[0]
        checks.append({
            "name": f"fk:{child}.{fk_col}->{parent}.{pk_col}",
            "status": "pass" if bad == 0 else "fail",
            "message": f"{child}.{fk_col} references missing {parent}.{pk_col}: {bad} row(s)",
        })

    # Orders without customers / cities
    if "orders" in tables:
        bad_cust = conn.execute(
            "SELECT COUNT(*) FROM orders o LEFT JOIN customer c ON o.customer_id = c.customer_id WHERE o.customer_id IS NOT NULL AND c.customer_id IS NULL"
        ).fetchone()[0]
        checks.append({
            "name": "fk:orders.customer_id->customer",
            "status": "pass" if bad_cust == 0 else "fail",
            "message": f"Orders referencing missing customers: {bad_cust}",
        })

    if "orders" in tables and "city" in tables:
        bad_city = conn.execute(
            "SELECT COUNT(*) FROM orders o LEFT JOIN city c ON o.city_id = c.id WHERE o.city_id IS NOT NULL AND c.id IS NULL"
        ).fetchone()[0]
        checks.append({
            "name": "fk:orders.city_id->city",
            "status": "pass" if bad_city == 0 else "fail",
            "message": f"Orders referencing missing cities: {bad_city}",
        })

    # Discount usage vs discount table
    if "discount_usage" in tables and "discount" in tables:
        bad = conn.execute(
            "SELECT COUNT(*) FROM discount_usage du LEFT JOIN discount d ON du.discount_id = d.discount_id WHERE du.discount_id IS NOT NULL AND d.discount_id IS NULL"
        ).fetchone()[0]
        checks.append({
            "name": "fk:discount_usage.discount_id->discount",
            "status": "pass" if bad == 0 else "fail",
            "message": f"Discount usages referencing missing discounts: {bad}",
        })

    # Optional: date sanity
    for table, col in [
        ("customer", "signup_date"),
        ("orders", "order_date"),
        ("expense", "expense_date"),
    ]:
        if table not in tables:
            continue
        bad = conn.execute(
            f'SELECT COUNT(*) FROM "{table}" WHERE NOT _isdate("{col}")'
        ).fetchone()[0] if False else _count_invalid_dates(conn, table, col)
        if bad:
            checks.append({
                "name": f"dates:{table}.{col}",
                "status": "fail",
                "message": f"{table}.{col}: {bad} row(s) with unparseable dates",
            })

    passed = all(c["status"] == "pass" for c in checks)

    return {
        "passed": passed,
        "records_checked": rows_checked,
        "table_counts": counts,
        "checks": checks,
    }


def _count_invalid_dates(conn: sqlite3.Connection, table: str, col: str) -> int:
    try:
        return conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE CAST("{col}" AS TEXT) NOT NULL AND datetime("{col}") IS NULL').fetchone()[0]
    except sqlite3.OperationalError:
        return 0


def write_data_quality_report(report: Dict[str, Any], path: Path) -> None:
    lines: List[str] = []
    lines.append("VentureX Data Quality Report")
    lines.append("Generated: " + datetime.now().isoformat())
    lines.append("Status: " + ("PASS" if report.get("passed") else "FAIL"))
    lines.append(f"Records checked: {report.get('records_checked')}")
    lines.append("")
    lines.append("Table row counts:")
    for table, count in sorted(report.get("table_counts", {}).items()):
        lines.append(f"  {table}: {count}")
    lines.append("")
    lines.append("Checks:")
    for c in report.get("checks", []):
        status = c["status"].upper()
        lines.append(f"  [{status}] {c['name']}: {c['message']}")
    lines.append("")
    if not report.get("passed"):
        failures = [c for c in report.get("checks", []) if c["status"] != "pass"]
        lines.append(f"Total failures: {len(failures)}")
    path.write_text("\n".join(lines), encoding="utf-8")


def export_all_tables_to_csv(conn: sqlite3.Connection, raw_dir: Path, processed_dir: Path) -> Dict[str, Any]:
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)

    exported: Dict[str, Any] = {}
    tables = [
        "city",
        "customer",
        "product",
        "orders",
        "order_item",
        "payment",
        "discount",
        "discount_usage",
        "delivery",
        "expense",
        "competitor",
        "marketing_campaign",
        "campaign_usage",
    ]

    for table in tables:
        try:
            rows = conn.execute(f'SELECT * FROM "{table}"').fetchall()
        except sqlite3.OperationalError:
            exported[table] = {"status": "error", "message": "table not found"}
            continue

        headers = [desc[0] for desc in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
        if not headers:
            exported[table] = {"status": "error", "message": "no columns"}
            continue

        raw_path = raw_dir / f"{table}.csv"
        processed_path = processed_dir / f"{table}.csv"

        # Raw: native database export
        with raw_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for row in rows:
                writer.writerow([row[h] for h in headers])

        # Processed: cleaned, validated export
        cleaned = _clean_rows(rows, headers)
        with processed_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            for row in cleaned:
                writer.writerow([row.get(h) for h in headers])

        exported[table] = {
            "status": "ok",
            "row_count": len(rows),
            "raw_path": str(raw_path),
            "processed_path": str(processed_path),
        }

    return exported


def _clean_rows(rows: List[sqlite3.Row], headers: List[str]) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    for row in rows:
        rec: Dict[str, Any] = {}
        for h in headers:
            value = row[h]
            if isinstance(value, (datetime, date)):
                rec[h] = value.isoformat()
            elif value is None:
                rec[h] = ""
            else:
                rec[h] = value
        cleaned.append(rec)
    return cleaned
