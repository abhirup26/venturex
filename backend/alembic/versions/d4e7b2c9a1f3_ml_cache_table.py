"""phase 14 ML prediction cache table and query indexes

Revision ID: d4e7b2c9a1f3
Revises: c8f3a1d6e2b4
Create Date: 2026-12-26 14:10:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = "d4e7b2c9a1f3"
down_revision = "c8f3a1d6e2b4"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "ml_prediction_cache" not in tables:
        op.create_table(
            "ml_prediction_cache",
            sa.Column("cache_key", sa.Text(), primary_key=True),
            sa.Column("model_name", sa.Text(), nullable=True),
            sa.Column("model_version", sa.Text(), nullable=True),
            sa.Column("payload", sa.Text(), nullable=False),
            sa.Column("created_at", sa.Text(), nullable=False),
            sa.Column("expires_at", sa.Text(), nullable=False),
        )
    cache_indexes = (
        {index["name"] for index in inspector.get_indexes("ml_prediction_cache")}
        if "ml_prediction_cache" in tables or bind.dialect.has_table(bind, "ml_prediction_cache")
        else set()
    )
    if "ix_ml_prediction_cache_expires" not in cache_indexes:
        op.create_index(
            "ix_ml_prediction_cache_expires",
            "ml_prediction_cache",
            ["expires_at"],
            unique=False,
        )

    index_specs = [
        ("ix_orders_customer_id", "orders", ["customer_id"]),
        ("ix_orders_order_date", "orders", ["order_date"]),
        ("ix_orders_status", "orders", ["status"]),
        ("ix_order_item_order_id", "order_item", ["order_id"]),
        ("ix_order_item_product_id", "order_item", ["product_id"]),
    ]
    for name, table_name, columns in index_specs:
        if table_name not in tables:
            continue
        existing = {index["name"] for index in inspector.get_indexes(table_name)}
        if name not in existing:
            op.create_index(name, table_name, columns, unique=False)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "ml_prediction_cache" in tables:
        op.drop_table("ml_prediction_cache")
    if "orders" in tables:
        existing = {index["name"] for index in inspector.get_indexes("orders")}
        for name in ("ix_orders_customer_id", "ix_orders_order_date", "ix_orders_status"):
            if name in existing:
                op.drop_index(name, table_name="orders")
    if "order_item" in tables:
        existing = {index["name"] for index in inspector.get_indexes("order_item")}
        for name in ("ix_order_item_order_id", "ix_order_item_product_id"):
            if name in existing:
                op.drop_index(name, table_name="order_item")
