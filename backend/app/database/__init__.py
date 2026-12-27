"""
Database setup for VentureX.

Uses Python's built-in sqlite3 for local development. The data access layer is
isolated so the project can migrate to PostgreSQL by swapping this module for a
SQLAlchemy/asyncpg implementation without touching routes or services.
"""

import sqlite3

from app.core.config import settings
from app.database.models import model_classes  # noqa: F401

# Follow VENTUREX_DATABASE_URL so the test suite (and any override) uses its own
# database file instead of the development one.
DB_PATH = settings.sqlite_file_path
DB_DIR = DB_PATH.parent


def get_connection(autocommit: bool = False) -> sqlite3.Connection:
    """Return a sqlite3 connection with row factory and ensure the schema exists."""
    conn = sqlite3.connect(str(DB_PATH), isolation_level=None if autocommit else "DEFERRED")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    _ensure_schema(conn)
    return conn


def _ensure_schema(conn: sqlite3.Connection) -> None:
    """Create all tables if they do not exist."""
    conn.execute("""
        CREATE TABLE IF NOT EXISTS city (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            city_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            state TEXT NOT NULL,
            population_estimate INTEGER NOT NULL DEFAULT 0,
            existing_quickbite_customers INTEGER NOT NULL DEFAULT 0,
            existing_quickbite_orders INTEGER NOT NULL DEFAULT 0,
            average_order_value REAL,
            order_growth_rate REAL,
            estimated_delivery_cost_per_order REAL NOT NULL DEFAULT 0,
            estimated_profitability REAL,
            has_quickbite_center INTEGER NOT NULL DEFAULT 0,
            notes TEXT,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS customer (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            city_id INTEGER NOT NULL,
            signup_date TEXT NOT NULL,
            segment TEXT,
            rfm_recency INTEGER,
            rfm_frequency INTEGER,
            rfm_monetary REAL,
            lifetime_value REAL,
            churn_risk TEXT,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (city_id) REFERENCES city(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS product (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            subcategory TEXT,
            price REAL NOT NULL CHECK (price >= 0),
            cost REAL NOT NULL CHECK (cost >= 0),
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE NOT NULL,
            customer_id TEXT NOT NULL,
            city_id INTEGER NOT NULL,
            discount_id TEXT,
            order_date TEXT NOT NULL,
            order_value REAL NOT NULL CHECK (order_value >= 0),
            status TEXT NOT NULL DEFAULT 'completed',
            is_return INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customer(customer_id),
            FOREIGN KEY (city_id) REFERENCES city(id),
            FOREIGN KEY (discount_id) REFERENCES discount(discount_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS campaign_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE NOT NULL,
            campaign_id TEXT NOT NULL,
            conversion_value REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (campaign_id) REFERENCES marketing_campaign(campaign_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS order_item (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT NOT NULL,
            product_id TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK (quantity >= 1),
            unit_price REAL NOT NULL CHECK (unit_price >= 0),
            unit_cost REAL NOT NULL CHECK (unit_cost >= 0),
            line_value REAL NOT NULL CHECK (line_value >= 0),
            line_cost REAL NOT NULL CHECK (line_cost >= 0),
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (product_id) REFERENCES product(product_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS payment (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            payment_id TEXT UNIQUE NOT NULL,
            order_id TEXT UNIQUE NOT NULL,
            amount REAL NOT NULL CHECK (amount >= 0),
            method TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'completed',
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS discount (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            discount_id TEXT UNIQUE NOT NULL,
            campaign_name TEXT NOT NULL,
            discount_type TEXT NOT NULL DEFAULT 'percent',
            value REAL NOT NULL CHECK (value >= 0),
            start_date TEXT NOT NULL,
            end_date TEXT,
            usage_limit INTEGER,
            used_count INTEGER NOT NULL DEFAULT 0,
            total_discount_given REAL NOT NULL DEFAULT 0,
            total_revenue_with_discount REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS discount_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE NOT NULL,
            discount_id TEXT NOT NULL,
            discount_applied REAL NOT NULL CHECK (discount_applied >= 0),
            order_value_before REAL NOT NULL CHECK (order_value_before >= 0),
            order_value_after REAL NOT NULL CHECK (order_value_after >= 0),
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (discount_id) REFERENCES discount(discount_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS delivery (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            delivery_id TEXT UNIQUE NOT NULL,
            order_id TEXT UNIQUE NOT NULL,
            delivery_fee REAL NOT NULL CHECK (delivery_fee >= 0),
            delivery_cost REAL NOT NULL CHECK (delivery_cost >= 0),
            delivery_time_minutes INTEGER NOT NULL CHECK (delivery_time_minutes >= 0),
            delivery_status TEXT NOT NULL DEFAULT 'delivered',
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS expense (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            expense_id TEXT UNIQUE NOT NULL,
            category TEXT NOT NULL,
            amount REAL NOT NULL CHECK (amount >= 0),
            expense_date TEXT NOT NULL,
            description TEXT,
            is_fixed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS competitor (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            competitor_id TEXT UNIQUE NOT NULL,
            city_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            estimated_market_share REAL NOT NULL CHECK (estimated_market_share >= 0 AND estimated_market_share <= 100),
            estimated_customers INTEGER NOT NULL CHECK (estimated_customers >= 0),
            estimated_revenue REAL NOT NULL CHECK (estimated_revenue >= 0),
            delivery_fee REAL,
            estimated_rating REAL,
            estimated_delivery_time INTEGER,
            source TEXT NOT NULL DEFAULT 'DEMO ESTIMATE',
            created_at TEXT NOT NULL,
            FOREIGN KEY (city_id) REFERENCES city(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS marketing_campaign (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_id TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            channel TEXT NOT NULL,
            city_id INTEGER,
            start_date TEXT NOT NULL,
            end_date TEXT,
            budget_inr REAL NOT NULL DEFAULT 0,
            spend_inr REAL NOT NULL DEFAULT 0,
            impressions INTEGER NOT NULL DEFAULT 0,
            clicks INTEGER NOT NULL DEFAULT 0,
            conversions INTEGER NOT NULL DEFAULT 0,
            acquired_customers INTEGER NOT NULL DEFAULT 0,
            total_revenue_attributed REAL NOT NULL DEFAULT 0,
            total_discount_cost REAL NOT NULL DEFAULT 0,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (city_id) REFERENCES city(id)
        )
    """)

    conn.execute("""
        CREATE TABLE IF NOT EXISTS campaign_usage (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id TEXT UNIQUE NOT NULL,
            campaign_id TEXT NOT NULL,
            conversion_value REAL NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (campaign_id) REFERENCES marketing_campaign(campaign_id)
        )
    """)


def _is_postgres() -> bool:
    return settings.database_url.startswith(("postgresql", "postgres://"))


class _PGCursor:
    """Adapt sqlite-style placeholders and bool flags for psycopg2."""

    def __init__(self, connection):
        from psycopg2.extras import RealDictCursor
        self._cursor = connection.cursor(cursor_factory=RealDictCursor)

    @staticmethod
    def _sql(sql: str, params) -> str:
        if isinstance(params, dict):
            import re
            sql = re.sub(r"(?<!:):([a-zA-Z_][a-zA-Z0-9_]*)", r"%(\1)s", sql)
        elif params is not None:
            sql = sql.replace("?", "%s")
        return sql

    @staticmethod
    def _row(value):
        if isinstance(value, bool):
            return int(value)
        return value

    def execute(self, sql, params=None):
        query = self._sql(sql, params)
        if isinstance(params, dict):
            params = {k: self._row(v) for k, v in params.items()}
        elif isinstance(params, (list, tuple)):
            params = tuple(self._row(v) for v in params)
        self._cursor.execute(query, params)
        return self

    def executemany(self, sql, rows):
        query = self._sql(sql, {})
        normalized = [
            {k: self._row(v) for k, v in row.items()} for row in rows
        ]
        self._cursor.executemany(query, normalized)
        return self

    def fetchall(self):
        return self._cursor.fetchall()

    def fetchone(self):
        return self._cursor.fetchone()

    def close(self):
        self._cursor.close()


class _PGConnection:
    def __init__(self, dsn: str):
        import psycopg2
        url = dsn.replace("postgresql+psycopg://", "postgresql://").replace(
            "postgres://", "postgresql://"
        )
        self._conn = psycopg2.connect(url)

    def cursor(self):
        return _PGCursor(self._conn)

    def execute(self, sql, params=None):
        cursor = self.cursor()
        cursor.execute(sql, params)
        return cursor

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()


def seed_data_if_empty() -> None:
    """Insert sample data once if the database is empty."""
    from app.database.seed import seed_everything as seed_all

    if _is_postgres():
        import logging
        logger = logging.getLogger(__name__)
        conn = _PGConnection(settings.database_url)
        count = conn.execute("SELECT COUNT(*) AS count FROM city").fetchone()["count"]
        if count == 0:
            logger.info("Seeding demo data into PostgreSQL")
            seed_all(conn)
            conn.commit()
            logger.info("PostgreSQL demo data seed complete")
        conn.close()
        return

    with get_connection(autocommit=True) as conn:
        count = conn.execute("SELECT COUNT(*) FROM city").fetchone()[0]
        if count == 0:
            conn.execute("PRAGMA foreign_keys=OFF")
            seed_all(conn)
            conn.execute("PRAGMA foreign_keys=ON")
        # Existing databases are left untouched: no reseeding, no data rewrites.

