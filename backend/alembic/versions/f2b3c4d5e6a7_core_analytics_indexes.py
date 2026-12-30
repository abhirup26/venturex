"""core analytics indexes

Revision ID: f2b3c4d5e6a7
Revises: e5f6a7b8c9d1
Create Date: 2026-12-30 04:00:00.000000

Adds indexes for the columns used most by dashboard, revenue, customer and
product queries. All indexes are created with IF NOT EXISTS so the migration is
safe to re-run and safe on databases that already have some indexes. The
downgrade only drops indexes; it never touches table data.
"""
from alembic import op

revision = "f2b3c4d5e6a7"
down_revision = "e5f6a7b8c9d1"
branch_labels = None
depends_on = None

INDEXES = [
    ("ix_orders_order_date", "orders", ["order_date"]),
    ("ix_orders_status", "orders", ["status"]),
    ("ix_orders_city_id", "orders", ["city_id"]),
    ("ix_orders_customer_id", "orders", ["customer_id"]),
    ("ix_order_item_order_id", "order_item", ["order_id"]),
    ("ix_order_item_product_id", "order_item", ["product_id"]),
    ("ix_customer_city_id", "customer", ["city_id"]),
    ("ix_product_category", "product", ["category"]),
    ("ix_expense_date", "expense", ["expense_date"]),
]


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        existing_tables = {
            row[0]
            for row in bind.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for name, table, columns in INDEXES:
            if table not in existing_tables:
                continue
            cols = ", ".join(f'"{column}"' for column in columns)
            bind.exec_driver_sql(
                f'CREATE INDEX IF NOT EXISTS "{name}" ON "{table}" ({cols})'
            )
        return
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns, unique=False, if_not_exists=True)


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        for name, _table, _columns in reversed(INDEXES):
            bind.exec_driver_sql(f'DROP INDEX IF EXISTS "{name}"')
        return
    for name, table, _columns in reversed(INDEXES):
        op.drop_index(name, table_name=table, if_exists=True)
